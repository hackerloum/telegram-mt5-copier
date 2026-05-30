from fastapi import APIRouter
from server.deps import reports, vps

router = APIRouter()


@router.post("/tools/export")
def export_csv():
    signals_path, trades_path = reports.export_csv()
    return {"signals_path": str(signals_path), "trades_path": str(trades_path)}


@router.post("/tools/vps-script")
def vps_script():
    path = vps.create_startup_script()
    return {"path": str(path)}
