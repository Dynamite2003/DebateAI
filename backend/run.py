import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv

env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
if os.path.exists(env_path):
    load_dotenv(env_path)

from app import create_app
from app.config import Config

app = create_app(Config)

if __name__ == "__main__":
    port = Config.FLASK_PORT
    debug = Config.FLASK_DEBUG
    print(f"\n  ⚖️  智辩 DebateAI 启动成功!")
    print(f"  🌐  访问地址: http://localhost:{port}")
    print(f"  🔧  调试模式: {'开启' if debug else '关闭'}")
    print()
    app.run(host="0.0.0.0", port=port, debug=debug, threaded=True)
