import json
import os
import ssl
import socket
import paho.mqtt.client as mqtt

# --- 配置区 ---
SERIAL = os.getenv("BAMBU_SERIAL", "")
ACCESS_CODE = os.getenv("BAMBU_ACCESS_CODE", "")
PRINTER_IP = os.getenv("BAMBU_PRINTER_IP", "")
PORT = 8883

def check_network(ip, port):
    """运维专用：连接前先检查 L4 连通性"""
    try:
        with socket.create_connection((ip, port), timeout=3):
            print(f"✅ [Network] 能够触达打印机 {ip}:{port}")
            return True
    except OSError as e:
        print(f"❌ [Network] 无法触达打印机: {e}")
        print("提示：请检查打印机 IP 是否变动，或 Mac mini 是否开启了 VPN/Tailscale 导致路由冲突。")
        return False

def on_connect(client, userdata, flags, rc, properties=None):
    """rc 为 0 代表连接成功"""
    if rc == 0:
        print("✅ [MQTT] 已成功连接到拓竹 Broker")
        client.subscribe(f"device/{SERIAL}/report")
    else:
        print(f"❌ [MQTT] 连接失败，错误码: {rc}")

def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload)
        # 拓竹的数据结构通常在 print 字段下
        if "print" in data:
            p = data["print"]
            # 提取喷嘴温度和打印进度
            nozzle_temp = p.get("nozzle_temper")
            mc_percent = p.get("mc_percent")
            
            if nozzle_temp is not None:
                print(f"🔥 喷嘴温度: {nozzle_temp}°C | 进度: {mc_percent}%")
    except Exception as e:
        print(f"解析错误: {e}")

# --- 主程序 ---

# 1. 预检网络
if check_network(PRINTER_IP, PORT):
    
    # 2. 初始化客户端 (兼容 paho-mqtt 2.0+ 语法)
    # 使用 CallbackAPIVersion.VERSION1 以兼容你之前的逻辑
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
    
    client.username_pw_set("bblp", ACCESS_CODE)
    client.on_connect = on_connect
    client.on_message = on_message

    # 3. TLS 配置：拓竹使用自签名证书，必须忽略校验
    client.tls_set(cert_reqs=ssl.CERT_NONE)
    client.tls_insecure_set(True)

    # 4. 建立连接
    try:
        print(f"正在尝试连接 {PRINTER_IP}...")
        client.connect(PRINTER_IP, PORT, 60)
        client.loop_forever()
    except Exception as e:
        print(f"💥 运行异常: {e}")
