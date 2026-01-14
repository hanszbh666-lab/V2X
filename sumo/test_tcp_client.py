"""
TCP客户端测试脚本
用于测试run_simulation.py的TCP指令接收功能
"""

import socket
import json
import time

def send_tls_command(tls_id, phase_index, host='localhost', port=6006):
    """
    发送信号灯控制指令到SUMO仿真
    
    参数:
        tls_id: 信号灯ID (例如: "center")
        phase_index: 相位索引 (0-3)
        host: 服务器地址
        port: 服务器端口
    """
    try:
        # 创建TCP socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((host, port))
        
        # 构建指令
        command = {
            "tls_id": tls_id,
            "phase_index": phase_index
        }
        
        # 发送JSON数据
        data = json.dumps(command)
        sock.send(data.encode('utf-8'))
        
        print(f"✓ 已发送指令: TLS={tls_id}, Phase={phase_index}")
        
        sock.close()
        return True
        
    except Exception as e:
        print(f"✗ 发送失败: {e}")
        return False


def main():
    """主函数 - 测试示例"""
    print("=" * 60)
    print("TCP信号灯控制测试客户端")
    print("=" * 60)
    print("确保run_simulation.py正在运行...")
    print()
    
    # 测试1: 切换到相位0 (东西绿灯)
    print("测试1: 切换信号灯到相位0 (东西绿灯)")
    send_tls_command("center", 0)
    time.sleep(2)
    
    # 测试2: 切换到相位1 (东西黄灯)
    print("\n测试2: 切换信号灯到相位1 (东西黄灯)")
    send_tls_command("center", 1)
    time.sleep(2)
    
    # 测试3: 切换到相位2 (南北绿灯)
    print("\n测试3: 切换信号灯到相位2 (南北绿灯)")
    send_tls_command("center", 2)
    time.sleep(2)
    
    # 测试4: 切换到相位3 (南北黄灯)
    print("\n测试4: 切换信号灯到相位3 (南北黄灯)")
    send_tls_command("center", 3)
    time.sleep(2)
    
    # 测试5: 无效相位 (应该被拒绝)
    print("\n测试5: 尝试无效相位4 (应该被拒绝)")
    send_tls_command("center", 4)
    
    print("\n" + "=" * 60)
    print("测试完成!")
    print("=" * 60)


if __name__ == "__main__":
    main()
