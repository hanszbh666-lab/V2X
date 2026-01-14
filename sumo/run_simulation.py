"""
SUMO TraCI 仿真控制脚本
功能：
1. 通过TraCI控制SUMO仿真运行
2. 输出fcd-output.xml（车辆浮动数据）
3. 输出tls_output.xml（信号灯状态数据）
4. 自动将XML文件转换为CSV格式
5. 实时通过UDP发送仿真数据到数据库服务（可选）
6. 通过TCP接收B端的信号灯控制指令（端口6006）
"""

import traci
import argparse
import os
import sys
import subprocess
import socket
import json
import threading
import queue
from pathlib import Path


# ============================================================
# 全局变量：TCP命令接收
# ============================================================
command_queue = queue.Queue()
tcp_server_running = False


def find_sumo_tools():
    """查找SUMO工具路径"""
    if 'SUMO_HOME' in os.environ:
        tools = os.path.join(os.environ['SUMO_HOME'], 'tools')
        return tools
    else:
        print("警告: 未设置SUMO_HOME环境变量")
        print("请设置SUMO_HOME环境变量或确保xml2csv.py在系统路径中")
        return None


def create_additional_file(filename, tls_output):
    """
    创建SUMO additional文件，用于配置信号灯状态输出
    """
    content = f"""<?xml version="1.0" encoding="UTF-8"?>
<additional xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/additional_file.xsd">
    <timedEvent type="SaveTLSStates" source="center" dest="{tls_output}"/>
</additional>
"""
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f"✓ 创建additional配置文件: {filename}")


def xml_to_csv(xml_file, csv_file=None):
    """
    将XML文件转换为CSV格式
    使用SUMO自带的xml2csv.py工具
    """
    if not os.path.exists(xml_file):
        print(f"警告: 文件 {xml_file} 不存在，跳过转换")
        return False
    
    # 如果未指定CSV文件名，自动生成
    if csv_file is None:
        csv_file = xml_file.rsplit('.', 1)[0] + '.csv'
    
    # 查找SUMO工具
    tools_path = find_sumo_tools()
    if tools_path:
        xml2csv_script = os.path.join(tools_path, 'xml', 'xml2csv.py')
        
        if os.path.exists(xml2csv_script):
            try:
                # 使用python运行xml2csv.py
                cmd = [sys.executable, xml2csv_script, xml_file, '-o', csv_file]
                result = subprocess.run(cmd, capture_output=True, text=True)
                
                if result.returncode == 0:
                    print(f"✓ 成功转换: {xml_file} -> {csv_file}")
                    return True
                else:
                    print(f"✗ 转换失败: {xml_file}")
                    if result.stderr:
                        print(f"  错误信息: {result.stderr}")
                    return False
            except Exception as e:
                print(f"✗ 转换出错: {xml_file}, 错误: {str(e)}")
                return False
        else:
            print(f"警告: 未找到xml2csv.py工具: {xml2csv_script}")
            return False
    else:
        print("警告: 无法找到SUMO工具路径，跳过XML转CSV")
        return False


def collect_simulation_data(step):
    """
    收集当前仿真步的车辆和信号灯数据
    
    参数:
        step: 当前仿真步数
    
    返回:
        dict: 包含vehicles和traffic_lights的字典
    """
    # 获取当前仿真时间
    sim_time = traci.simulation.getTime()
    
    # 收集车辆数据
    vehicles = []
    vehicle_ids = traci.vehicle.getIDList()
    
    for veh_id in vehicle_ids:
        try:
            position = traci.vehicle.getPosition(veh_id)
            speed = traci.vehicle.getSpeed(veh_id)
            angle = traci.vehicle.getAngle(veh_id)
            lane_id = traci.vehicle.getLaneID(veh_id)
            
            vehicles.append({
                "id": veh_id,
                "x": round(position[0], 2),
                "y": round(position[1], 2),
                "speed": round(speed, 2),
                "angle": round(angle, 2),
                "lane": lane_id
            })
        except Exception as e:
            # 忽略单个车辆数据获取失败
            pass
    
    # 收集信号灯数据
    traffic_lights = []
    tls_ids = traci.trafficlight.getIDList()
    
    for tls_id in tls_ids:
        try:
            phase = traci.trafficlight.getPhase(tls_id)
            state = traci.trafficlight.getRedYellowGreenState(tls_id)
            
            traffic_lights.append({
                "id": tls_id,
                "phase": phase,
                "state": state
            })
        except Exception as e:
            # 忽略单个信号灯数据获取失败
            pass
    
    return {
        "sim_time": round(sim_time, 2),
        "frame_id": step,
        "vehicles": vehicles,
        "traffic_lights": traffic_lights
    }


def tcp_command_server(port=6006):
    """
    TCP服务器线程：接收来自B端的信号灯控制指令
    
    指令格式: {"tls_id": "center", "phase_index": 0}
    phase_index 有效范围: 0-3
    
    参数:
        port: TCP监听端口
    """
    global tcp_server_running
    
    try:
        server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server_socket.bind(('0.0.0.0', port))
        server_socket.listen(5)
        server_socket.settimeout(1.0)  # 设置超时以便响应退出信号
        
        print(f"✓ TCP指令服务器启动: 0.0.0.0:{port}")
        
        while tcp_server_running:
            try:
                conn, addr = server_socket.accept()
                
                # 接收数据
                data = conn.recv(1024)
                if data:
                    try:
                        cmd = json.loads(data.decode('utf-8'))
                        
                        # 验证命令格式
                        if 'tls_id' in cmd and 'phase_index' in cmd:
                            # 验证相位索引范围 (0-3)
                            phase_index = cmd['phase_index']
                            if 0 <= phase_index <= 3:
                                command_queue.put(cmd)
                                print(f"  [TCP] 收到指令: TLS={cmd['tls_id']}, Phase={phase_index}")
                            else:
                                print(f"  [TCP] 无效相位索引: {phase_index} (有效范围: 0-3)")
                        else:
                            print(f"  [TCP] 无效指令格式: {cmd}")
                    except json.JSONDecodeError:
                        print(f"  [TCP] JSON解析失败")
                    except Exception as e:
                        print(f"  [TCP] 处理错误: {e}")
                
                conn.close()
                
            except socket.timeout:
                # 超时是正常的，继续循环检查退出信号
                continue
            except Exception as e:
                if tcp_server_running:
                    print(f"  [TCP] 接收错误: {e}")
                break
        
        server_socket.close()
        print("✓ TCP指令服务器已关闭")
        
    except Exception as e:
        print(f"✗ TCP服务器启动失败: {e}")


def send_udp_data(sock, data, udp_host="localhost", udp_port=5005):
    """
    通过UDP发送数据
    
    参数:
        sock: UDP socket对象
        data: 要发送的字典数据
        udp_host: 目标主机
        udp_port: 目标端口
    """
    try:
        json_data = json.dumps(data)
        sock.sendto(json_data.encode('utf-8'), (udp_host, udp_port))
        return True
    except Exception as e:
        # 静默失败，避免影响仿真
        return False


def run_simulation(use_gui=False, duration=3600, enable_udp=False):
    """
    运行SUMO仿真
    
    参数:
        use_gui: 是否使用GUI模式
        duration: 仿真时长（秒）
        enable_udp: 是否启用UDP数据发送
    """
    global tcp_server_running
    
    # 启动TCP指令服务器线程
    tcp_server_running = True
    tcp_thread = threading.Thread(target=tcp_command_server, args=(6006,), daemon=True)
    tcp_thread.start()
    
    # 输出文件路径
    fcd_output = "fcd-output.xml"
    tls_output = "tls_output.xml"
    
    # 创建additional文件用于配置信号灯输出
    additional_file = "additional_output.xml"
    create_additional_file(additional_file, tls_output)
    
    # UDP配置
    udp_socket = None
    udp_host = "localhost"
    udp_port = 5005
    udp_send_count = 0
    udp_error_count = 0
    
    if enable_udp:
        try:
            udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            print(f"✓ UDP发送已启用: {udp_host}:{udp_port}")
        except Exception as e:
            print(f"✗ UDP Socket创建失败: {e}")
            enable_udp = False
    
    # 配置SUMO命令
    sumo_binary = "sumo-gui" if use_gui else "sumo"
    sumo_cmd = [
        sumo_binary,
        "-c", "config.sumocfg",
        "--fcd-output", fcd_output,
        "--additional-files", additional_file
    ]
    
    # 非GUI模式下自动开始和退出
    if not use_gui:
        sumo_cmd.extend(["--start", "--quit-on-end"])
    
    print("=" * 60)
    print("SUMO TraCI 仿真控制")
    print("=" * 60)
    print(f"模式: {'GUI' if use_gui else '命令行'}")
    print(f"仿真时长: {duration} 秒")
    print(f"UDP数据发送: {'启用' if enable_udp else '禁用'}")
    print(f"TCP指令接收: 启用 (端口6006)")
    print(f"输出文件:")
    print(f"  - {fcd_output} (车辆浮动数据)")
    print(f"  - {tls_output} (信号灯状态)")
    print("=" * 60)
    
    try:
        # 启动SUMO
        print("\n正在启动SUMO...")
        traci.start(sumo_cmd)
        print("✓ SUMO已启动")
        
        # 运行仿真
        print(f"\n开始仿真 (0 - {duration} 秒)...")
        step = 0
        tls_control_count = 0  # 信号灯控制计数
        progress_interval = 10  # 进度更新间隔（秒）
        
        while step < duration:
            # 处理TCP指令队列（在主线程中执行TraCI命令）
            while not command_queue.empty():
                try:
                    cmd = command_queue.get_nowait()
                    tls_id = cmd['tls_id']
                    phase_index = cmd['phase_index']
                    
                    # 执行信号灯相位切换
                    traci.trafficlight.setPhase(tls_id, phase_index)
                    tls_control_count += 1
                    print(f"\n  [控制] 信号灯 '{tls_id}' 切换到相位 {phase_index}")
                    
                except queue.Empty:
                    break
                except Exception as e:
                    print(f"\n  [控制] 执行失败: {e}")
            
            # 执行仿真步进
            traci.simulationStep()
            step += 1
            
            # UDP数据发送
            if enable_udp and udp_socket:
                try:
                    # 收集仿真数据
                    sim_data = collect_simulation_data(step)
                    
                    # 发送UDP数据
                    if send_udp_data(udp_socket, sim_data, udp_host, udp_port):
                        udp_send_count += 1
                    else:
                        udp_error_count += 1
                except Exception as e:
                    udp_error_count += 1
            
            # 显示进度
            if step % progress_interval == 0 or step == duration:
                progress = (step / duration) * 100
                bar_length = 40
                filled = int(bar_length * step / duration)
                bar = '█' * filled + '-' * (bar_length - filled)
                
                if enable_udp:
                    print(f"\r进度: [{bar}] {progress:.1f}% ({step}/{duration}s) | UDP发送: {udp_send_count}", end='', flush=True)
                else:
                    print(f"\r进度: [{bar}] {progress:.1f}% ({step}/{duration}s)", end='', flush=True)
        
        print("\n\n✓ 仿真完成!")
        
        # 获取基本统计信息
        departed = traci.simulation.getDepartedNumber()
        arrived = traci.simulation.getArrivedNumber()
        
        print(f"\n仿真统计:")
        print(f"  - 出发车辆: {departed}")
        print(f"  - 到达车辆: {arrived}")
        print(f"  - 信号灯控制次数: {tls_control_count}")
        
        if enable_udp:
            print(f"\nUDP发送统计:")
            print(f"  - 成功发送: {udp_send_count} 帧")
            print(f"  - 发送失败: {udp_error_count} 帧")
        
    except traci.exceptions.FatalTraCIError as e:
        print(f"\n✗ TraCI错误: {e}")
        return False
    except KeyboardInterrupt:
        print("\n\n⚠ 用户中断仿真")
        return False
    except Exception as e:
        print(f"\n✗ 发生错误: {e}")
        return False
    finally:
        # 关闭TCP服务器
        tcp_server_running = False
        
        # 关闭UDP socket
        if udp_socket:
            try:
                udp_socket.close()
            except:
                pass
        
        # 关闭TraCI连接
        try:
            traci.close()
            print("✓ TraCI连接已关闭")
        except:
            pass
    
    # 转换XML到CSV
    print("\n" + "=" * 60)
    print("开始转换XML文件为CSV格式...")
    print("=" * 60)
    
    xml_to_csv(fcd_output, "fcd-output.csv")
    xml_to_csv(tls_output, "tls_output.csv")
    
    print("\n" + "=" * 60)
    print("所有任务完成！")
    print("=" * 60)
    print(f"输出文件位置: {os.path.abspath('.')}")
    print(f"  XML文件: {fcd_output}, {tls_output}")
    print(f"  CSV文件: fcd-output.csv, tls_output.csv")
    print("=" * 60)
    
    return True


def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description='SUMO TraCI 仿真控制脚本',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run_simulation.py                    # 命令行模式运行
  python run_simulation.py --gui              # GUI模式运行
  python run_simulation.py --enable-udp       # 启用UDP数据发送
  python run_simulation.py --duration 1800    # 运行30分钟
  python run_simulation.py --gui --enable-udp # GUI模式+UDP发送
        """
    )
    
    parser.add_argument(
        '--gui',
        action='store_true',
        help='使用GUI模式运行SUMO（默认：命令行模式）'
    )
    
    parser.add_argument(
        '--duration',
        type=int,
        default=3600,
        help='仿真时长（秒），默认：3600秒（1小时）'
    )
    
    parser.add_argument(
        '--enable-udp',
        action='store_true',
        help='启用UDP数据发送到数据库服务（localhost:5005）'
    )
    
    args = parser.parse_args()
    
    # 检查配置文件是否存在
    if not os.path.exists('config.sumocfg'):
        print("✗ 错误: 未找到config.sumocfg文件")
        print("  请确保在sumo目录下运行此脚本")
        return 1
    
    # 运行仿真
    success = run_simulation(
        use_gui=args.gui, 
        duration=args.duration,
        enable_udp=args.enable_udp
    )
    
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
