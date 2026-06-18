import asyncio
import json
import os
import ssl
import time
from typing import Any, Dict, Optional, List

import paho.mqtt.client as mqtt
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware # 导入中间件

# ====== 运维配置区 ======
SERIAL = os.getenv("BAMBU_SERIAL", "")
ACCESS_CODE = os.getenv("BAMBU_ACCESS_CODE", "")
PRINTER_IP = os.getenv("BAMBU_PRINTER_IP", "")
TOPIC = f"device/{SERIAL}/report"

app = FastAPI(title="Bambu Monitor Pro (CORS Enabled)", version="0.3.6")

# ====== CORS 配置 ======
# 作为 Geek，你可以将下面的 "*" 替换为你具体的 Cloudflare Pages 域名以增强安全性
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # 允许所有来源访问，方便调试
    allow_credentials=True,
    allow_methods=["*"], # 允许所有 HTTP 方法 (GET, POST 等)
    allow_headers=["*"], # 允许所有请求头
)

class State:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.last_msg_ts: Optional[float] = None
        self.nozzle_temp: Optional[float] = None
        self.bed_temp: Optional[float] = None
        self.progress: Optional[int] = None
        self.gcode_state: Optional[str] = None
        self.ams_trays: List[Dict[str, Any]] = []
        self.raw_last: Optional[Dict[str, Any]] = None

state = State()

def on_message(client, userdata, msg):
    try:
        payload = msg.payload.decode("utf-8", errors="ignore")
        data = json.loads(payload)
        p = data.get("print", {}) if isinstance(data, dict) else {}
        
        trays_update = None
        if "ams" in p and isinstance(p["ams"], dict):
            ams_list = p["ams"].get("ams", [])
            # Bambu MQTT: the "active tray" lives inside the AMS subtree, not at print root.
            # - tray_now: id of the tray currently feeding the printer (e.g. "0")
            # - tray_tar: id of the target tray during a filament change
            ams_sub = p["ams"]
            tray_now = str(ams_sub.get("tray_now", "")) if ams_sub.get("tray_now") is not None else ""
            tray_tar = str(ams_sub.get("tray_tar", "")) if ams_sub.get("tray_tar") is not None else ""
            # Iterate ALL AMS modules (A1 has 2 AMS Lite ports; don't hardcode [0])
            all_trays: List[Dict[str, Any]] = []
            for module in ams_list:
                module_id = str(module.get("id", ""))
                for tray in module.get("tray", []):
                    tid = str(tray.get("id"))
                    all_trays.append({
                        "id": f"{module_id}/{tid}",
                        "type": tray.get("tray_type"),
                        "color": f"#{tray.get('tray_color', '000000')[:6]}",
                        "remain": tray.get("remain"),
                        # Currently feeding == "now"; pending change == "tar" (lighter highlight)
                        "is_active": (tid == tray_now),
                        "is_pending": (tid == tray_tar and tid != tray_now),
                    })
            if all_trays:
                trays_update = all_trays

        ext = {
            "nozzle": p.get("nozzle_temper"),
            "bed": p.get("bed_temper"),
            "progress": p.get("mc_percent"),
            "state": p.get("gcode_state"),
            "trays": trays_update 
        }

        loop = userdata["loop"]
        asyncio.run_coroutine_threadsafe(update_state(data, ext), loop)
    except Exception as e:
        print(f"⚠️ 解析异常: {e}")

async def update_state(raw, ext):
    async with state.lock:
        state.last_msg_ts = time.time()
        state.raw_last = raw
        if ext["nozzle"] is not None: state.nozzle_temp = ext["nozzle"]
        if ext["bed"] is not None: state.bed_temp = ext["bed"]
        if ext["progress"] is not None: state.progress = ext["progress"]
        if ext["state"] is not None: state.gcode_state = ext["state"]
        if ext["trays"] is not None and len(ext["trays"]) > 0:
            state.ams_trays = ext["trays"]

mqtt_client: Optional[mqtt.Client] = None

@app.on_event("startup")
async def startup():
    global mqtt_client
    loop = asyncio.get_running_loop()
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, userdata={"loop": loop})
    c.username_pw_set("bblp", ACCESS_CODE)

    def on_connect(cl, ud, fl, rc):
        if rc == 0:
            print(f"✅ [MQTT] 已连接，订阅 {TOPIC}")
            cl.subscribe(TOPIC)
        else:
            print(f"❌ [MQTT] 连接失败 rc={rc}（常见原因：Access Code / Serial 不匹配，或机器重置后凭据变了）")

    c.on_connect = on_connect
    c.on_message = on_message
    c.tls_set(cert_reqs=ssl.CERT_NONE)
    c.tls_insecure_set(True)
    try:
        c.connect(PRINTER_IP, 8883, 60)
        c.loop_start()
        mqtt_client = c
        print(f"📡 已启动 MQTT 订阅: {PRINTER_IP}")
    except Exception as e:
        print(f"❌ 初始连接失败: {e}")

@app.on_event("shutdown")
async def shutdown():
    if mqtt_client:
        mqtt_client.loop_stop()
        mqtt_client.disconnect()

@app.get("/status")
async def get_status():
    async with state.lock:
        now = time.time()
        age = now - state.last_msg_ts if state.last_msg_ts else None
        return {
            "online": (age < 30) if age is not None else False,
            "print": {
                "state": state.gcode_state or "UNKNOWN",
                "progress": f"{state.progress}%" if state.progress is not None else "0%",
                "nozzle_temp": f"{state.nozzle_temp}°C" if state.nozzle_temp else None,
                "bed_temp": f"{state.bed_temp}°C" if state.bed_temp else None,
            },
            "ams_lite": {
                "count": len(state.ams_trays),
                "trays": state.ams_trays
            },
            "meta": {
                "age_s": round(age, 2) if age is not None else None,
                "last_update": state.last_msg_ts
            }
        }