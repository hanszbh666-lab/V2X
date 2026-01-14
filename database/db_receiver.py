"""
智能交通云控平台 - B端数据库入库服务
功能：
1. 监听UDP 5005端口接收仿真数据
2. 批量写入MySQL数据库（50帧或1秒触发）
3. 自动重连机制和异常处理
4. 实时统计和日志记录
"""

import socket
import json
import pymysql
import threading
import time
import signal
import sys
from datetime import datetime
from queue import Queue
from pymysql.cursors import DictCursor
from typing import Dict, List
from collections import defaultdict

# FastAPI 相关导入
from fastapi import FastAPI, Query, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn
import asyncio


# ============================================================
# 配置参数
# ============================================================
class Config:
    # UDP配置
    UDP_IP = "0.0.0.0"
    UDP_PORT = 5005
    BUFFER_SIZE = 65535  # UDP最大包大小
    
    # MySQL配置
    DB_HOST = "localhost"
    DB_PORT = 3306
    DB_USER = "root"
    DB_PASSWORD = "123456"
    DB_NAME = "traffic_cloud_platform"
    
    # 批量写入配置
    BATCH_SIZE = 50  # 积累50帧数据
    BATCH_TIMEOUT = 1.0  # 或1秒超时
    
    # 连接池配置
    POOL_SIZE = 5
    POOL_MAX_OVERFLOW = 10
    
    # HTTP API配置（数据出库）
    API_HOST = "0.0.0.0"
    API_PORT = 8001  # 注意：建议改为8001


# ============================================================
# 数据库管理器
# ============================================================
class DatabaseManager:
    def __init__(self):
        self.connection = None
        self.last_connect_time = 0
        self.connect_retry_interval = 5  # 重连间隔（秒）
        self.connect()
    
    def connect(self):
        """连接数据库，带重连机制"""
        try:
            if self.connection:
                try:
                    self.connection.close()
                except:
                    pass
            
            self.connection = pymysql.connect(
                host=Config.DB_HOST,
                port=Config.DB_PORT,
                user=Config.DB_USER,
                password=Config.DB_PASSWORD,
                database=Config.DB_NAME,
                charset='utf8mb4',
                autocommit=False,  # 手动提交以支持批量操作
                connect_timeout=10,
                read_timeout=30,
                write_timeout=30
            )
            self.last_connect_time = time.time()
            print(f"✓ 数据库连接成功: {Config.DB_HOST}:{Config.DB_PORT}/{Config.DB_NAME}")
            return True
        except Exception as e:
            print(f"✗ 数据库连接失败: {e}")
            return False
    
    def ensure_connection(self):
        """确保数据库连接有效"""
        try:
            if self.connection:
                self.connection.ping(reconnect=True)
                return True
        except:
            pass
        
        # 避免频繁重连
        if time.time() - self.last_connect_time < self.connect_retry_interval:
            return False
        
        print("⚠ 数据库连接断开，尝试重连...")
        return self.connect()
    
    def batch_insert_vehicles(self, vehicle_data_list):
        """批量插入车辆数据"""
        if not vehicle_data_list:
            return 0
        
        if not self.ensure_connection():
            return 0
        
        try:
            cursor = self.connection.cursor()
            
            sql = """
                INSERT INTO vehicle_logs 
                (sim_time, veh_id, x, y, speed, angle, lane_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """
            
            # 准备批量数据
            values = [
                (
                    data['sim_time'],
                    data['veh_id'],
                    data['x'],
                    data['y'],
                    data['speed'],
                    data['angle'],
                    data['lane_id']
                )
                for data in vehicle_data_list
            ]
            
            # 批量插入
            affected_rows = cursor.executemany(sql, values)
            self.connection.commit()
            cursor.close()
            
            return affected_rows
        
        except Exception as e:
            print(f"✗ 车辆数据插入失败: {e}")
            try:
                self.connection.rollback()
            except:
                pass
            return 0
    
    def batch_insert_traffic_lights(self, tls_data_list):
        """批量插入信号灯数据"""
        if not tls_data_list:
            return 0
        
        if not self.ensure_connection():
            return 0
        
        try:
            cursor = self.connection.cursor()
            
            sql = """
                INSERT INTO tls_logs 
                (sim_time, tls_id, phase_index, state_string)
                VALUES (%s, %s, %s, %s)
            """
            
            # 准备批量数据
            values = [
                (
                    data['sim_time'],
                    data['tls_id'],
                    data['phase_index'],
                    data['state_string']
                )
                for data in tls_data_list
            ]
            
            # 批量插入
            affected_rows = cursor.executemany(sql, values)
            self.connection.commit()
            cursor.close()
            
            return affected_rows
        
        except Exception as e:
            print(f"✗ 信号灯数据插入失败: {e}")
            try:
                self.connection.rollback()
            except:
                pass
            return 0
    
    def query_history(self, start_time: float, end_time: float) -> Dict[str, Dict]:
        """
        查询历史数据（按数据入库时间 created_at 查询）
        
        Args:
            start_time: 起始时间戳（Unix时间戳，秒）
            end_time: 结束时间戳（Unix时间戳，秒）
        
        Returns:
            按 sim_time 分组的数据字典：
            {
                "10.0": {
                    "vehicles": [{"id": "veh_1", "x": 100.5, ...}],
                    "traffic_lights": [{"id": "center", "phase": 0, "state": "GGrr"}]
                },
                "10.5": {...}
            }
        """
        if not self.ensure_connection():
            raise Exception("数据库连接失败")
        
        try:
            cursor = self.connection.cursor(DictCursor)
            
            # 查询车辆数据（按 created_at 范围查询）
            veh_sql = """
                SELECT sim_time, veh_id as id, x, y, speed, angle, lane_id as lane
                FROM vehicle_logs
                WHERE UNIX_TIMESTAMP(created_at) BETWEEN %s AND %s
                ORDER BY created_at, veh_id
            """
            cursor.execute(veh_sql, (start_time, end_time))
            vehicle_rows = cursor.fetchall()
            
            # 查询信号灯数据（按 created_at 范围查询）
            tls_sql = """
                SELECT sim_time, tls_id as id, phase_index as phase, state_string as state
                FROM tls_logs
                WHERE UNIX_TIMESTAMP(created_at) BETWEEN %s AND %s
                ORDER BY created_at, tls_id
            """
            cursor.execute(tls_sql, (start_time, end_time))
            tls_rows = cursor.fetchall()
            
            cursor.close()
            
            # 按 sim_time 分组聚合（保持前端兼容性）
            result = defaultdict(lambda: {"vehicles": [], "traffic_lights": []})
            
            for row in vehicle_rows:
                sim_time_key = str(float(row['sim_time']))
                result[sim_time_key]["vehicles"].append({
                    "id": row['id'],
                    "x": float(row['x']),
                    "y": float(row['y']),
                    "speed": float(row['speed']),
                    "angle": float(row['angle']),
                    "lane": row['lane']
                })
            
            for row in tls_rows:
                sim_time_key = str(float(row['sim_time']))
                result[sim_time_key]["traffic_lights"].append({
                    "id": row['id'],
                    "phase": int(row['phase']),
                    "state": row['state']
                })
            
            return dict(result)
        
        except Exception as e:
            print(f"✗ 历史数据查询失败: {e}")
            raise
    
    def close(self):
        """关闭数据库连接"""
        if self.connection:
            try:
                self.connection.close()
                print("✓ 数据库连接已关闭")
            except:
                pass


# ============================================================
# UDP数据接收器
# ============================================================
class UDPReceiver:
    def __init__(self, db_manager):
        self.db_manager = db_manager
        self.socket = None
        self.running = False
        
        # 数据缓冲区
        self.vehicle_buffer = []
        self.tls_buffer = []
        self.frame_count = 0
        self.last_flush_time = time.time()
        
        # 统计信息
        self.stats = {
            'total_frames': 0,
            'total_vehicles': 0,
            'total_tls': 0,
            'success_batches': 0,
            'failed_batches': 0,
            'parse_errors': 0
        }
        
        # 锁保护
        self.buffer_lock = threading.Lock()
    
    def start(self):
        """启动UDP服务"""
        try:
            # 创建UDP socket
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.socket.bind((Config.UDP_IP, Config.UDP_PORT))
            self.socket.settimeout(0.1)  # 设置超时以便响应退出信号
            
            self.running = True
            
            print("=" * 60)
            print("智能交通云控平台 - 数据库入库服务")
            print("=" * 60)
            print(f"UDP监听: {Config.UDP_IP}:{Config.UDP_PORT}")
            print(f"数据库: {Config.DB_HOST}:{Config.DB_PORT}/{Config.DB_NAME}")
            print(f"批量策略: {Config.BATCH_SIZE}帧 或 {Config.BATCH_TIMEOUT}秒")
            print("=" * 60)
            print("✓ 服务已启动，等待数据...")
            print("  按 Ctrl+C 退出\n")
            
            # 启动定时刷新线程
            flush_thread = threading.Thread(target=self._auto_flush_worker, daemon=True)
            flush_thread.start()
            
            # 主循环接收数据
            while self.running:
                try:
                    data, addr = self.socket.recvfrom(Config.BUFFER_SIZE)
                    self._process_data(data)
                except socket.timeout:
                    continue
                except Exception as e:
                    if self.running:
                        print(f"⚠ 接收数据错误: {e}")
        
        except Exception as e:
            print(f"✗ UDP服务启动失败: {e}")
        finally:
            self.stop()
    
    def _process_data(self, data):
        """处理接收到的数据"""
        try:
            # 解析JSON
            json_data = json.loads(data.decode('utf-8'))
            
            sim_time = json_data.get('sim_time', 0)
            vehicles = json_data.get('vehicles', [])
            traffic_lights = json_data.get('traffic_lights', [])
            
            # 广播到WebSocket客户端（实时推送）
            try:
                ws_manager.broadcast_sync({
                    'type': 'realtime',
                    'sim_time': sim_time,
                    'vehicles': vehicles,
                    'traffic_lights': traffic_lights
                })
            except Exception as e:
                # 忽略WebSocket广播错误，不影响数据入库
                pass
            
            with self.buffer_lock:
                # 添加到缓冲区
                for veh in vehicles:
                    self.vehicle_buffer.append({
                        'sim_time': sim_time,
                        'veh_id': veh['id'],
                        'x': veh['x'],
                        'y': veh['y'],
                        'speed': veh['speed'],
                        'angle': veh['angle'],
                        'lane_id': veh['lane']
                    })
                
                for tls in traffic_lights:
                    self.tls_buffer.append({
                        'sim_time': sim_time,
                        'tls_id': tls['id'],
                        'phase_index': tls['phase'],
                        'state_string': tls['state']
                    })
                
                self.frame_count += 1
                self.stats['total_frames'] += 1
                self.stats['total_vehicles'] += len(vehicles)
                self.stats['total_tls'] += len(traffic_lights)
                
                # 检查是否需要刷新
                if self.frame_count >= Config.BATCH_SIZE:
                    self._flush_to_db()
        
        except json.JSONDecodeError as e:
            self.stats['parse_errors'] += 1
            print(f"⚠ JSON解析错误: {e}")
        except Exception as e:
            print(f"⚠ 数据处理错误: {e}")
    
    def _flush_to_db(self):
        """将缓冲区数据写入数据库"""
        if not self.vehicle_buffer and not self.tls_buffer:
            return
        
        # 复制缓冲区并清空
        vehicles_to_insert = self.vehicle_buffer.copy()
        tls_to_insert = self.tls_buffer.copy()
        
        self.vehicle_buffer.clear()
        self.tls_buffer.clear()
        self.frame_count = 0
        self.last_flush_time = time.time()
        
        # 插入数据库
        try:
            veh_count = self.db_manager.batch_insert_vehicles(vehicles_to_insert)
            tls_count = self.db_manager.batch_insert_traffic_lights(tls_to_insert)
            
            if veh_count > 0 or tls_count > 0:
                self.stats['success_batches'] += 1
                now = datetime.now().strftime('%H:%M:%S')
                print(f"[{now}] ✓ 批量写入: 车辆 {veh_count} 条, 信号灯 {tls_count} 条 "
                      f"(总帧数: {self.stats['total_frames']})")
            else:
                self.stats['failed_batches'] += 1
        
        except Exception as e:
            self.stats['failed_batches'] += 1
            print(f"✗ 批量写入失败: {e}")
    
    def _auto_flush_worker(self):
        """定时刷新工作线程"""
        while self.running:
            time.sleep(0.1)
            
            with self.buffer_lock:
                # 检查超时
                if self.frame_count > 0:
                    elapsed = time.time() - self.last_flush_time
                    if elapsed >= Config.BATCH_TIMEOUT:
                        self._flush_to_db()
    
    def stop(self):
        """停止服务"""
        print("\n正在停止服务...")
        self.running = False
        
        # 刷新剩余数据
        with self.buffer_lock:
            if self.vehicle_buffer or self.tls_buffer:
                print("正在写入剩余数据...")
                self._flush_to_db()
        
        # 关闭socket
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
        
        # 打印统计信息
        print("\n" + "=" * 60)
        print("服务统计信息:")
        print("=" * 60)
        print(f"  接收帧数: {self.stats['total_frames']}")
        print(f"  车辆记录: {self.stats['total_vehicles']}")
        print(f"  信号灯记录: {self.stats['total_tls']}")
        print(f"  成功批次: {self.stats['success_batches']}")
        print(f"  失败批次: {self.stats['failed_batches']}")
        print(f"  解析错误: {self.stats['parse_errors']}")
        print("=" * 60)
        print("✓ 服务已停止")


# ============================================================
# FastAPI 应用（HTTP 数据出库服务）
# ============================================================
app = FastAPI(
    title="智能交通云控平台 - 数据服务API",
    description="提供历史轨迹数据查询接口",
    version="1.0.0"
)

# 配置CORS（允许前端跨域请求）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应限制具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 全局数据库管理器（将在main中初始化）
global_db_manager: DatabaseManager = None


# ============================================================
# WebSocket 管理器（实时数据推送）
# ============================================================
class WebSocketManager:
    def __init__(self):
        self.active_connections: set = set()
        self.loop = None
        self._lock = threading.Lock()
    
    async def connect(self, websocket: WebSocket):
        """接受WebSocket连接"""
        await websocket.accept()
        with self._lock:
            self.active_connections.add(websocket)
            # 保存事件循环引用
            if not self.loop:
                self.loop = asyncio.get_event_loop()
        print(f"[WebSocket] 客户端已连接，当前连接数: {len(self.active_connections)}")
    
    def disconnect(self, websocket: WebSocket):
        """断开WebSocket连接"""
        with self._lock:
            self.active_connections.discard(websocket)
        print(f"[WebSocket] 客户端已断开，当前连接数: {len(self.active_connections)}")
    
    async def broadcast(self, message: dict):
        """广播消息到所有连接的客户端"""
        if not self.active_connections:
            return
        
        disconnected = set()
        connections_copy = self.active_connections.copy()
        
        for connection in connections_copy:
            try:
                await connection.send_json(message)
            except Exception as e:
                print(f"[WebSocket] 发送失败: {e}")
                disconnected.add(connection)
        
        # 清理断开的连接
        for conn in disconnected:
            self.disconnect(conn)
    
    def broadcast_sync(self, message: dict):
        """从同步代码调用的广播方法"""
        with self._lock:
            if not self.active_connections or not self.loop:
                return
            
            # 在事件循环中调度广播任务
            asyncio.run_coroutine_threadsafe(self.broadcast(message), self.loop)

ws_manager = WebSocketManager()


# ============================================================
# Pydantic 模型
# ============================================================
class TLSControlRequest(BaseModel):
    """信号灯控制请求模型"""
    tls_id: str
    phase_index: int


@app.get("/")
async def root():
    """API根路径"""
    return {
        "service": "智能交通云控平台 - 数据服务API",
        "version": "1.0.0",
        "endpoints": {
            "history": "/api/history?start_time=0.0&end_time=100.0",
            "control_tls": "/api/control/tls (POST)"
        }
    }


@app.post("/api/control/tls")
async def control_traffic_light(req: TLSControlRequest):
    """
    信号灯控制API - 向仿真端下发相位切换指令
    
    请求体：
    {
        "tls_id": "center",
        "phase_index": 0
    }
    
    相位映射（方案1）：
    - Phase 0: 南北绿灯（东西红灯）
    - Phase 1: 南北黄灯过渡
    - Phase 2: 东西绿灯（南北红灯）
    - Phase 3: 东西黄灯过渡
    
    返回：
    {
        "status": "success",
        "message": "Command sent to simulation",
        "tls_id": "center",
        "phase_index": 0
    }
    """
    # 参数校验
    if req.phase_index not in [0, 1, 2, 3]:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid phase_index: {req.phase_index}. Valid range: 0-3"
        )
    
    # TCP Client连接仿真端
    try:
        client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        client_socket.settimeout(2.0)  # 2秒超时
        
        # 连接仿真端TCP服务器
        client_socket.connect(('127.0.0.1', 6006))
        
        # 构建JSON指令
        command = {
            "tls_id": req.tls_id,
            "phase_index": req.phase_index
        }
        
        # 发送指令
        payload = json.dumps(command).encode('utf-8')
        client_socket.sendall(payload)
        client_socket.close()
        
        print(f"[API] ✓ 控制指令已发送: TLS={req.tls_id}, Phase={req.phase_index}")
        
        return {
            "status": "success",
            "message": "Command sent to simulation",
            "tls_id": req.tls_id,
            "phase_index": req.phase_index
        }
    
    except ConnectionRefusedError:
        print(f"[API] ✗ 连接被拒绝: 仿真端未启动或TCP服务器未就绪")
        raise HTTPException(
            status_code=503,
            detail="Simulation offline: Cannot connect to TCP server (port 6006)"
        )
    
    except socket.timeout:
        print(f"[API] ✗ 连接超时")
        raise HTTPException(
            status_code=504,
            detail="Gateway timeout: Simulation not responding"
        )
    
    except Exception as e:
        print(f"[API] ✗ 控制指令发送失败: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Internal error: {str(e)}"
        )


@app.get("/")
async def root():
    """API根路径"""
    return {
        "service": "智能交通云控平台 - 数据服务API",
        "version": "1.0.0",
        "endpoints": {
            "history": "/api/history?start_time=0.0&end_time=100.0"
        }
    }


@app.websocket("/ws/live")
async def websocket_live(websocket: WebSocket):
    """
    实时数据推送WebSocket端点
    
    客户端连接后将持续接收实时车辆和信号灯数据
    数据格式：
    {
        "type": "realtime",
        "sim_time": 10.5,
        "vehicles": [...],
        "traffic_lights": [...]
    }
    """
    await ws_manager.connect(websocket)
    try:
        while True:
            # 保持连接，等待客户端消息（如果有的话）
            try:
                data = await asyncio.wait_for(websocket.receive_text(), timeout=1.0)
                # 可以处理客户端发来的命令（如订阅特定数据）
            except asyncio.TimeoutError:
                # 正常超时，继续循环
                pass
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception as e:
        print(f"[WebSocket] 连接错误: {e}")
        ws_manager.disconnect(websocket)


@app.get("/api/history")
async def get_history(
    start_time: float = Query(..., description="起始时间（Unix时间戳，秒）", ge=0),
    end_time: float = Query(..., description="结束时间（Unix时间戳，秒）", ge=0)
):
    """
    查询历史轨迹数据（冷路径 Cold Path）
    
    参数：
    - start_time: 起始时间（Unix旲间戳，秒，如 1704614400 对应 2024-01-07 14:00:00）
    - end_time: 结束时间（Unix时间戳，秒，如 1704618000 对应 2024-01-07 15:00:00）
    
    返回格式：
    {
        "10.0": {
            "vehicles": [{"id": "veh_1", "x": 100.5, "y": 200.3, "speed": 13.5, "angle": 90.0, "lane": "edge1_0"}],
            "traffic_lights": [{"id": "center", "phase": 0, "state": "GGrr"}]
        },
        "10.5": {...}
    }
    """
    # 参数验证
    if start_time >= end_time:
        raise HTTPException(status_code=400, detail="start_time 必须小于 end_time")
    
    if end_time - start_time > 3600:  # 限制单次查询不超过1小时数据
        raise HTTPException(status_code=400, detail="时间范围过大，单次查询不能超过3600秒")
    
    if not global_db_manager:
        raise HTTPException(status_code=503, detail="数据库服务未就绪")
    
    try:
        from datetime import datetime as dt
        start_dt = dt.fromtimestamp(start_time).strftime('%Y-%m-%d %H:%M:%S')
        end_dt = dt.fromtimestamp(end_time).strftime('%Y-%m-%d %H:%M:%S')
        print(f"[API] 收到历史查询请求: {start_dt} ~ {end_dt}")
        
        data = global_db_manager.query_history(start_time, end_time)
        
        # 统计返回数据
        frame_count = len(data)
        total_vehicles = sum(len(frame["vehicles"]) for frame in data.values())
        total_tls = sum(len(frame["traffic_lights"]) for frame in data.values())
        
        print(f"[API] ✓ 查询成功: {frame_count}帧, 车辆{total_vehicles}条, 信号灯{total_tls}条")
        
        return {
            "success": True,
            "data": data,
            "meta": {
                "start_time": start_time,
                "end_time": end_time,
                "frame_count": frame_count,
                "total_vehicles": total_vehicles,
                "total_tls": total_tls
            }
        }
    
    except Exception as e:
        print(f"[API] ✗ 查询失败: {e}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


# ============================================================
# 主程序
# ============================================================
def signal_handler(sig, frame):
    """处理Ctrl+C信号"""
    print("\n\n⚠ 接收到退出信号...")
    sys.exit(0)


def run_fastapi_server():
    """运行FastAPI HTTP服务（独立线程）"""
    uvicorn.run(
        app,
        host=Config.API_HOST,
        port=Config.API_PORT,
        log_level="info"
    )


def main():
    """主函数 - 启动双线程服务"""
    global global_db_manager
    
    # 注册信号处理
    signal.signal(signal.SIGINT, signal_handler)
    
    # 创建数据库管理器（全局共享）
    global_db_manager = DatabaseManager()
    
    # 创建UDP接收器
    receiver = UDPReceiver(global_db_manager)
    
    print("\n" + "=" * 60)
    print("启动模式：双线程服务")
    print("=" * 60)
    print(f"[线程1] UDP入库服务: {Config.UDP_IP}:{Config.UDP_PORT}")
    print(f"[线程2] HTTP API服务: {Config.API_HOST}:{Config.API_PORT}")
    print("=" * 60 + "\n")
    
    try:
        # 启动FastAPI HTTP服务（独立线程）
        api_thread = threading.Thread(target=run_fastapi_server, daemon=True)
        api_thread.start()
        print("✓ HTTP API服务线程已启动\n")
        
        # 主线程运行UDP接收服务
        receiver.start()
    
    except KeyboardInterrupt:
        print("\n⚠ 接收到退出信号...")
    finally:
        # 清理资源
        receiver.stop()
        global_db_manager.close()
        print("\n✓ 所有服务已停止")


if __name__ == "__main__":
    main()
