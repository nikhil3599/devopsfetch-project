#!/usr/bin/env python3
"""
devopsfetch: retrieve system information (ports, docker, nginx, users) and run in monitor mode.
"""

import argparse
import subprocess
import shutil
import sys
import os
import re
from datetime import datetime
from tabulate import tabulate
import json
import glob
import time

LOGFILE = '/var/log/devopsfetch/devopsfetch.log'


def run(cmd, capture=True):
    """Run a shell command and return its output."""
    try:
        if capture:
            out = subprocess.check_output(cmd, shell=True, stderr=subprocess.DEVNULL)
            return out.decode('utf-8', errors='replace')
        else:
            subprocess.check_call(cmd, shell=True)
            return ''
    except subprocess.CalledProcessError:
        return ''


def fmt_table(rows, headers):
    """Format a list of lists as a readable table."""
    return tabulate(rows, headers=headers, tablefmt='grid')


# ---------------- PORTS ---------------- #

def list_ports():
    """List active ports and services."""
    if shutil.which('ss'):
        out = run("ss -tulpen")
    elif shutil.which('netstat'):
        out = run("netstat -tulpen")
    else:
        return "No ss/netstat available on PATH"

    return out or "No active ports found."


def port_details(port):
    """Detailed info about a specific port."""
    if shutil.which('lsof'):
        out = run(f"lsof -nP -i :{port}")
    elif shutil.which('ss'):
        out = run(f"ss -tulpen sport = :{port}")
    else:
        out = "No lsof/ss available"
    return out or f"No data for port {port}\n"


# ---------------- DOCKER ---------------- #

def list_docker():
    """List Docker images and containers."""
    if not shutil.which('docker'):
        return "Docker CLI not found on PATH"

    images = run('docker images --format "{{json .}}"').splitlines()
    rows = []
    for line in images:
        try:
            img = json.loads(line)
            rows.append([img.get('Repository'), img.get('Tag'), img.get('ID'),
                         img.get('CreatedSince'), img.get('Size')])
        except Exception:
            continue

    ps = run('docker ps -a --format "{{json .}}"').splitlines()
    crows = []
    for line in ps:
        try:
            c = json.loads(line)
            crows.append([c.get('ID'), c.get('Image'), c.get('Command'),
                          c.get('RunningFor'), c.get('Status'), c.get('Ports'),
                          c.get('Names')])
        except Exception:
            continue

    out = ""
    if rows:
        out += "Docker Images:\n" + fmt_table(rows, ["Repository", "Tag", "ID", "Created", "Size"]) + "\n\n"
    if crows:
        out += "Docker Containers:\n" + fmt_table(crows, ["ID", "Image", "Command", "Created", "Status", "Ports", "Name"])
    return out or "No Docker data found."


def docker_details(container):
    """Detailed info about a container."""
    if not shutil.which('docker'):
        return "Docker CLI not found on PATH"
    out = run(f"docker inspect {container}")
    return out or f"No details for container {container}\n"


# ---------------- NGINX ---------------- #

def find_nginx_sites():
    paths = []
    for pat in ["/etc/nginx/sites-enabled/*", "/etc/nginx/conf.d/*"]:
        for p in glob.glob(pat):
            if os.path.isfile(p):
                paths.append(p)
    return sorted(set(paths))


def parse_nginx_domains():
    files = find_nginx_sites()
    rows = []
    headers = ["Domain", "Listen", "Path", "SSL", "Root/Proxy"]

    for f in files:
        try:
            txt = open(f).read()
        except Exception:
            continue
        names = re.findall(r"server_name\\s+([^;]+);", txt)
        listens = re.findall(r"listen\\s+([^;]+);", txt)
        ssl = "yes" if "ssl_certificate" in txt else "no"
        root = re.search(r"root\\s+([^;]+);", txt)
        proxy = re.search(r"proxy_pass\\s+([^;]+);", txt)
        what = root.group(1).strip() if root else (proxy.group(1).strip() if proxy else "")
        for n in names:
            rows.append([n.strip(), ",".join(listens), f, ssl, what])
    return fmt_table(rows, headers) if rows else "No Nginx sites found."


def nginx_domain_details(domain):
    files = find_nginx_sites()
    for f in files:
        txt = open(f).read()
        if domain in txt:
            listens = re.findall(r"listen\\s+([^;]+);", txt)
            names = re.findall(r"server_name\\s+([^;]+);", txt)
            root = re.search(r"root\\s+([^;]+);", txt)
            ssl = "yes" if "ssl_certificate" in txt else "no"
            ssl_cert = re.findall(r"ssl_certificate\\s+([^;]+);", txt)
            return json.dumps({
                "config_path": f,
                "listen": listens,
                "server_name": names,
                "root": root.group(1).strip() if root else "",
                "ssl": ssl,
                "ssl_cert": ssl_cert
            }, indent=2)
    return f"Domain {domain} not found.\n"


# ---------------- USERS ---------------- #

def list_users():
    rows = []
    try:
        etc = open('/etc/passwd').read().splitlines()
    except Exception:
        return "Cannot read /etc/passwd"

    for line in etc:
        parts = line.split(':')
        if len(parts) < 7:
            continue
        user, _, uid, gid, _, home, shell = parts
        rows.append([user, uid, gid, home, shell])
    return fmt_table(rows, ["User", "UID", "GID", "Home", "Shell"])


def user_details(user):
    pw = [l for l in open('/etc/passwd').read().splitlines() if l.startswith(user + ':')]
    if not pw:
        return f"User {user} not found.\n"
    parts = pw[0].split(':')
    info = {
        "user": parts[0],
        "uid": parts[2],
        "gid": parts[3],
        "home": parts[5],
        "shell": parts[6]
    }
    return json.dumps(info, indent=2)


# ---------------- MONITORING ---------------- #

def monitor_cycle():
    out = []
    out.append(f"=== devopsfetch snapshot: {datetime.now().isoformat()} ===")
    out.append("\\n-- PORTS --\\n" + list_ports())
    out.append("\\n-- DOCKER --\\n" + list_docker())
    out.append("\\n-- NGINX --\\n" + parse_nginx_domains())
    out.append("\\n-- USERS --\\n" + list_users())

    os.makedirs(os.path.dirname(LOGFILE), exist_ok=True)
    with open(LOGFILE, 'a') as f:
        f.write("\\n".join(out) + "\\n")
    return "\\n".join(out)


# ---------------- MAIN ---------------- #

def main():
    p = argparse.ArgumentParser(description="devopsfetch — system info & monitor")
    p.add_argument('-p', '--port', nargs='?', const='__LIST__', help='List a_
