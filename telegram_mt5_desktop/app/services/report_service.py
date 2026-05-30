import csv
from pathlib import Path


class ReportService:
    def __init__(self, database, output_dir: Path):
        self.database = database
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def export_csv(self) -> tuple[Path, Path]:
        signals, trades = self.database.export_signals_and_trades()
        signals_path = self.output_dir / "signals_report.csv"
        trades_path = self.output_dir / "trades_report.csv"
        self._write_rows(signals_path, signals)
        self._write_rows(trades_path, trades)
        return signals_path, trades_path

    @staticmethod
    def _write_rows(path: Path, rows) -> None:
        with path.open("w", newline="", encoding="utf-8") as handle:
            if not rows:
                return
            writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
            writer.writeheader()
            for row in rows:
                writer.writerow(dict(row))

