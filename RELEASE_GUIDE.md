# AntigWebUI Release Guide

Standard workflow for creating a "Plug-and-Play" portable release.

## 1. Environment Setup (One-time)
If the `python/` folder does not exist:
1. Download **Python Embeddable Package** (e.g., Python 3.10) into `AntigWebUI/`.
2. Extract to `AntigWebUI/python/`.
3. Edit `python/python310._pth`: Uncomment `import site`.
4. Install pip:
   ```bash
   curl https://bootstrap.pypa.io/get-pip.py -o get-pip.py
   python/python.exe get-pip.py
   del get-pip.py
   ```
5. Install dependencies:
   ```bash
   python/python.exe -m pip install -r requirements.txt
   ```

## 2. Prepare Code
1. Ensure `run.bat` points to `python\python.exe`.
2. Delete any development artifacts:
   - `build/`
   - `dist/`
   - `*.spec`
   - `__pycache__`

## 3. Package
Zip the entire `AntigWebUI` folder.

```powershell
# From the parent directory
Compress-Archive -Path AntigWebUI -DestinationPath AntigWebUI_Portable_vX.X.zip
```

## 4. Release
Upload the zip file to GitHub Releases.
