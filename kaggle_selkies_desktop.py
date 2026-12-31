# Ubuntu 22.04 XFCE desktop streamed with Selkies, for a Kaggle notebook cell.
# Settings -> Internet must be ON.
import os, re, secrets, socket, subprocess, time

VERSION = "2.3.1"
PORT = 6901
USER = "user"
PASSWORD = secrets.token_urlsafe(12)   # new random password each run
HOME = os.path.expanduser("~")

def sh(cmd):
    r = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-3000:], r.stderr[-3000:])
        raise RuntimeError(f"Command failed: {cmd}")

def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, mode)

print("[1/4] Installing desktop...")
sh("apt-get update -y")
sh("DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "
   "xfce4 xfce4-terminal xfconf dbus-x11 yaru-theme-gtk yaru-theme-icon "
   "fonts-ubuntu plank ubuntu-wallpapers-jammy curl ca-certificates")

print("[2/4] Installing Chrome, Selkies and cloudflared...")
sh("cd /tmp && curl -fsSLO https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb")
sh(f"cd /tmp && curl -fsSLO https://github.com/selkies-project/selkies/releases/download/{VERSION}/selkies-{VERSION}-amd64.deb")
sh("cd /tmp && curl -fsSLO https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb")
sh(f"cd /tmp && DEBIAN_FRONTEND=noninteractive apt-get install -y "
   f"./google-chrome-stable_current_amd64.deb ./selkies-{VERSION}-amd64.deb ./cloudflared-linux-amd64.deb")
sh("sed -i 's|^Exec=/usr/bin/google-chrome-stable|Exec=/usr/bin/google-chrome-stable --no-sandbox --test-type|' "
   "/usr/share/applications/google-chrome.desktop")

print("[3/4] Theme and dock...")
write(f"{HOME}/.config/plank/dock1/settings",
      "[PlankDockPreferences]\nPosition=0\nAlignment=3\nTheme=Transparent\nIconSize=48\nHideMode=0\n")  # 0 = left
for name, app in [("chrome", "google-chrome"), ("terminal", "xfce4-terminal"), ("files", "thunar")]:
    write(f"{HOME}/.config/plank/dock1/launchers/{name}.dockitem",
          f"[PlankDockItemPreferences]\nLauncher=file:///usr/share/applications/{app}.desktop\n")

# Runs inside the XFCE session once it has started
write(f"{HOME}/.local/bin/jammy-look.sh", '''#!/bin/sh
sleep 5
set_str() { xfconf-query -c "$1" -p "$2" -n -t string -s "$3"; }
set_str xsettings /Net/ThemeName Yaru-dark
set_str xsettings /Net/IconThemeName Yaru
set_str xsettings /Gtk/FontName "Ubuntu 11"
set_str xfwm4 /general/theme Yaru-dark
for p in $(xfconf-query -c xfce4-desktop -l | grep last-image); do
    xfconf-query -c xfce4-desktop -p "$p" -s /usr/share/backgrounds/Jammy-Jellyfish_WP_4096x2304_Grey.png
done
plank &
''', 0o755)
write(f"{HOME}/.config/autostart/jammy-look.desktop",
      f"[Desktop Entry]\nType=Application\nName=Jammy look\nExec={HOME}/.local/bin/jammy-look.sh\n")

print("[4/4] Starting Selkies and the tunnel...")
env = dict(os.environ,
           USER=os.environ.get("USER", "root"),
           XDG_RUNTIME_DIR="/tmp/runtime-selkies",
           SELKIES_QUARANTINE_XDG="off",               # use the config written above
           SELKIES_BASIC_AUTH_PASSWORD=PASSWORD)
os.makedirs(env["XDG_RUNTIME_DIR"], mode=0o700, exist_ok=True)

selkies = subprocess.Popen(
    ["selkies", "session", "--session=xfce", f"--port={PORT}",
     "--enable-https=false", f"--basic-auth-user={USER}"],
    env=env, stdout=open("/tmp/selkies.log", "w"), stderr=subprocess.STDOUT)

for _ in range(60):
    if selkies.poll() is not None:
        break
    try:
        socket.create_connection(("127.0.0.1", PORT), timeout=1).close()
        break
    except OSError:
        time.sleep(1)
else:
    print("Selkies is slow to start.")
if selkies.poll() is not None:
    print(open("/tmp/selkies.log").read()[-4000:])
    raise RuntimeError("Selkies exited, see the log above")

tunnel = subprocess.Popen(
    ["cloudflared", "tunnel", "--url", f"http://localhost:{PORT}"],
    stdout=open("/tmp/cloudflared.log", "w"), stderr=subprocess.STDOUT)

url = None
for _ in range(60):
    m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", open("/tmp/cloudflared.log").read())
    if m:
        url = m.group(0)
        break
    time.sleep(1)

if not url:
    print(open("/tmp/cloudflared.log").read()[-3000:])
    raise RuntimeError("No tunnel URL, run the cell again")

print(f"\nOpen:     {url}\nUser:     {USER}\nPassword: {PASSWORD}\n")

# Keeps the cell running. Stopping the cell shuts everything down.
try:
    while selkies.poll() is None and tunnel.poll() is None:
        time.sleep(30)
    print(open("/tmp/selkies.log").read()[-3000:])
finally:
    tunnel.terminate()
    selkies.terminate()
