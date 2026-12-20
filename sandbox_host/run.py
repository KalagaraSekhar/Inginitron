"""Run the sandbox API with TLS, bound to a private interface address."""
import os
from pathlib import Path

import uvicorn


if __name__ == "__main__":
    host = os.getenv("INGINITRON_SANDBOX_BIND_HOST", "127.0.0.1")
    port = int(os.getenv("INGINITRON_SANDBOX_PORT", "8765"))
    certfile = Path(os.getenv("INGINITRON_SANDBOX_TLS_CERTFILE", ""))
    keyfile = Path(os.getenv("INGINITRON_SANDBOX_TLS_KEYFILE", ""))
    if not certfile.is_file() or not keyfile.is_file():
        raise RuntimeError(
            "INGINITRON_SANDBOX_TLS_CERTFILE and TLS_KEYFILE must reference readable TLS files."
        )
    uvicorn.run(
        "sandbox_host.main:app",
        host=host,
        port=port,
        workers=1,
        access_log=False,
        ssl_certfile=str(certfile),
        ssl_keyfile=str(keyfile),
    )
