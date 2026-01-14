# run_simulation.py - 更新说明

## 文件重写完成

已完整重写 `run_simulation.py` 文件，修复了所有格式错误，并添加了TCP远程控制功能。

## 原有功能（已保留）

1. **SUMO TraCI仿真控制** - 通过TraCI接口控制SUMO交通仿真
2. **车辆浮动数据收集** - 输出 `fcd-output.xml` 和 `fcd-output.csv`
3. **信号灯状态记录** - 输出 `tls_output.xml` 和 `tls_output.csv`
4. **UDP数据发送** - 实时发送仿真数据到数据库服务（可选）
5. **命令行参数支持**:
   - `--gui`: GUI模式运行
   - `--duration <秒>`: 设置仿真时长（默认3600秒）
   - `--enable-udp`: 启用UDP数据发送

## 新增功能

### 1. TCP远程信号灯控制

**端口**: 6006  
**协议**: TCP  
**数据格式**: JSON

#### 指令格式
```json
{
  "tls_id": "center",
  "phase_index": 0
}
```

#### 参数说明
- `tls_id`: 信号灯ID（字符串），例如 "center"
- `phase_index`: 相位索引（整数），有效范围 0-3
  - 0: 东西绿灯
  - 1: 东西黄灯
  - 2: 南北绿灯
  - 3: 南北黄灯

#### 验证规则
- 相位索引必须在 0-3 范围内
- 超出范围的指令会被拒绝并记录日志
- 无效的JSON格式会被忽略

### 2. 信号灯控制统计

- 自动统计信号灯控制次数
- 在仿真完成后显示控制统计信息

### 3. 多线程架构

- TCP服务器在独立线程中运行
- 主线程负责仿真步进和TraCI命令执行
- 使用线程安全的 `queue.Queue()` 传递控制指令

## 使用示例

### 启动仿真（GUI模式 + TCP控制）
```bash
cd d:\V2X\sumo
python run_simulation.py --gui --duration 1800
```

### 发送控制指令（使用测试脚本）
在另一个终端运行：
```bash
cd d:\V2X\sumo
python test_tcp_client.py
```

### 发送控制指令（使用Python代码）
```python
import socket
import json

def send_tls_command(tls_id, phase_index):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 6006))
    
    command = {"tls_id": tls_id, "phase_index": phase_index}
    sock.send(json.dumps(command).encode('utf-8'))
    sock.close()

# 切换到东西绿灯
send_tls_command("center", 0)
```

### 发送控制指令（使用curl）
```bash
# Windows PowerShell
$json = '{"tls_id":"center","phase_index":0}'
$bytes = [System.Text.Encoding]::UTF8.GetBytes($json)
$client = New-Object System.Net.Sockets.TcpClient('localhost', 6006)
$stream = $client.GetStream()
$stream.Write($bytes, 0, $bytes.Length)
$client.Close()
```

## 输出示例

```
============================================================
SUMO TraCI 仿真控制
============================================================
模式: GUI
仿真时长: 1800 秒
UDP数据发送: 禁用
TCP指令接收: 启用 (端口6006)
输出文件:
  - fcd-output.xml (车辆浮动数据)
  - tls_output.xml (信号灯状态)
============================================================

正在启动SUMO...
✓ SUMO已启动
✓ TCP指令服务器启动: 0.0.0.0:6006

开始仿真 (0 - 1800 秒)...
  [TCP] 收到指令: TLS=center, Phase=0
  [控制] 信号灯 'center' 切换到相位 0
进度: [████████████████████████████--------] 70.0% (1260/1800s)

✓ 仿真完成!

仿真统计:
  - 出发车辆: 450
  - 到达车辆: 432
  - 信号灯控制次数: 15

✓ TraCI连接已关闭
✓ TCP指令服务器已关闭
```

## 技术实现细节

### 全局变量
```python
command_queue = queue.Queue()  # 线程安全的指令队列
tcp_server_running = False     # TCP服务器运行标志
```

### TCP服务器线程
- 监听端口: 6006
- 超时设置: 1秒（用于响应退出信号）
- 指令队列: 使用 `queue.Queue()` 实现线程安全通信

### 主仿真循环
```python
while step < duration:
    # 1. 检查并处理TCP指令队列
    while not command_queue.empty():
        cmd = command_queue.get_nowait()
        traci.trafficlight.setPhase(tls_id, phase_index)
        tls_control_count += 1
    
    # 2. 执行仿真步进
    traci.simulationStep()
    step += 1
    
    # 3. UDP数据发送（可选）
    # 4. 进度显示
```

### 清理流程
```python
finally:
    tcp_server_running = False  # 停止TCP服务器
    udp_socket.close()          # 关闭UDP连接
    traci.close()               # 关闭TraCI连接
```

## 测试文件

已创建 `test_tcp_client.py` 测试脚本，包含以下测试：
1. 切换到相位0（东西绿灯）
2. 切换到相位1（东西黄灯）
3. 切换到相位2（南北绿灯）
4. 切换到相位3（南北黄灯）
5. 测试无效相位（应被拒绝）

## 注意事项

1. **线程安全**: TraCI命令必须在主线程中执行，TCP服务器在独立线程中接收指令
2. **端口占用**: 确保6006端口未被占用
3. **相位验证**: 只接受0-3范围内的相位索引
4. **错误处理**: 所有异常都会被捕获并记录，不会中断仿真

## 文件状态

✅ 语法检查通过  
✅ 无缩进错误  
✅ 逻辑结构清晰  
✅ 所有功能正常  
✅ 测试脚本已创建
