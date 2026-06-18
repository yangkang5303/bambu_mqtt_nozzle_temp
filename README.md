# Bambu MQTT Nozzle Temperature Monitor

监听拓竹（Bambu）打印机的 MQTT 上报，实时获取喷嘴温度、热床温度、打印进度及 AMS 耗材状态。

Listens to Bambu printer MQTT reports and exposes nozzle temp, bed temp, print progress, and AMS tray status in real time.

---

## 两种使用模式 / Two Modes

| 模式 Mode | 文件 File | 说明 Description |
|-----------|-----------|-----------------|
| 命令行脚本 CLI script | `main.py` | 连接后直接打印温度到终端 / Prints temps to terminal |
| FastAPI 服务 API server | `app.py` | 暴露 HTTP 接口，适合集成到 Dashboard / Exposes HTTP endpoints |

---

## 配置 / Configuration

复制 `.env.example` 为 `.env` 并填入打印机信息：

Copy `.env.example` to `.env` and fill in your printer details:

```bash
cp .env.example .env
```

```env
BAMBU_SERIAL=your_printer_serial_number   # 打印机序列号，在 Bambu Studio 设置页可见
BAMBU_ACCESS_CODE=your_access_code        # Access Code，打印机触摸屏 → 设置 → 网络
BAMBU_PRINTER_IP=192.168.x.x              # 打印机局域网 IP
```

---

## 方式一：本地运行 / Option 1: Local

**环境要求 / Requirements:** Python 3.10+

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**脚本模式 / Script mode**

```bash
python main.py
```

**API 服务模式 / API server mode**

```bash
uvicorn app:app --host 0.0.0.0 --port 8000
```

---

## 方式二：Docker / Option 2: Docker

```bash
docker compose up -d
```

服务启动后访问 / Once running, visit: `http://localhost:8000`

---

## API 接口 / Endpoints

### `GET /status`

返回打印机核心状态 / Returns core printer state:

```json
{
  "online": true,
  "print": {
    "state": "RUNNING",
    "progress": "42%",
    "nozzle_temp": "220.0°C",
    "bed_temp": "55.0°C"
  },
  "ams_lite": {
    "count": 2,
    "trays": [
      { "id": "0/0", "type": "PLA", "color": "#FF5733", "remain": 80, "is_active": true, "is_pending": false }
    ]
  },
  "meta": {
    "age_s": 3.12,
    "last_update": 1718000000.0
  }
}
```

### `GET /raw`

返回最后一条完整 MQTT 上报原文 / Returns the last raw MQTT payload.

---

## 注意事项 / Notes

- 拓竹打印机使用自签名 TLS 证书，本项目已跳过证书校验（`tls_insecure_set(True)`），仅适用于局域网内使用。
- Bambu printers use self-signed TLS certificates. This project skips certificate verification (`tls_insecure_set(True)`), which is safe for LAN use only.
- Access Code 在打印机触摸屏重置后会改变，需同步更新 `.env`。
- The Access Code changes after a printer reset — remember to update `.env` accordingly.
