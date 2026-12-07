"""Packaged/development desktop API entry point. Token and data paths are inherited from the native host."""
import argparse
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, required=True)
    args = parser.parse_args()
    if not os.getenv('VAIKUNTH_RUNTIME_TOKEN'):
        parser.error('desktop runtime token is required')
    if os.getenv('VAIKUNTH_RUNTIME_MODE') != 'desktop':
        parser.error('desktop runtime mode is required')
    root = Path(os.getenv('APPDATA', str(Path.home()))) / 'Vaikunth'
    os.environ.setdefault('VAIKUNTH_SETUP_DIR', str(root / 'setup'))
    os.environ.setdefault('VAIKUNTH_AI_DIR', str(root / 'ai'))
    os.environ.setdefault('VAIKUNTH_VOICE_DIR', str(root / 'voice'))
    os.environ.setdefault('VAIKUNTH_VISION_DIR', str(root / 'vision'))
    os.environ.setdefault('VAIKUNTH_MODEL', 'llama3.2:latest')
    import uvicorn
    from backend.main import app
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=args.port, reload=False, log_level='warning', access_log=False))
    app.state.desktop_server = server
    server.run()


if __name__ == '__main__':
    main()
