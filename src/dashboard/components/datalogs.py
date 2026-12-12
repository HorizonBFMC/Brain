import io
import os
import re
import zipfile

from flask import jsonify, send_file

# DataLogger folders are named <YYYYmmdd_HHMMSS>; anything else is refused
# (stops requests like "../../.env" from reading other files on the Pi).
RUN_NAME = re.compile(r"^\d{8}_\d{6}$")


class DatalogManager:
    """Lists and zips the DataLogger runs in runtime/temp/datalogs."""

    def __init__(self, repo_path):
        self.base_dir = os.path.join(repo_path, "runtime", "temp", "datalogs")

    def _run_dir(self, run):
        if not RUN_NAME.match(run or ""):
            return None
        path = os.path.join(self.base_dir, run)
        return path if os.path.isdir(path) else None

    def handle_list(self):
        runs = []
        if os.path.isdir(self.base_dir):
            for name in sorted(os.listdir(self.base_dir), reverse=True):  # newest first
                path = self._run_dir(name)
                if not path:
                    continue
                files = [f for f in os.listdir(path) if f.endswith(".csv")]
                size = sum(os.path.getsize(os.path.join(path, f)) for f in files)
                runs.append({
                    "name": name,
                    "files": sorted(files),
                    "size_bytes": size,
                    "modified": os.path.getmtime(path),
                })
        return jsonify({"success": True, "runs": runs})

    def handle_download(self, run):
        path = self._run_dir(run)
        if not path:
            return jsonify({"success": False, "error": "Run not found"}), 404

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in sorted(os.listdir(path)):
                if f.endswith(".csv"):
                    zf.write(os.path.join(path, f), arcname=f"{run}/{f}")
        buffer.seek(0)
        return send_file(buffer, mimetype="application/zip",
                         as_attachment=True, download_name=f"datalog_{run}.zip")
