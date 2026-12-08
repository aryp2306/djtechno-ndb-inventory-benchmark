"""Shared environment/configuration. Requires PyMySQL only when database is accessed."""
import os
from pathlib import Path

def environment():
    e={}
    f=Path(__file__).resolve().parents[1]/'.env'
    if f.exists():
        for line in f.read_text().splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                k,v=line.split('=',1);e[k.strip()]=v.strip()
    e.update(os.environ)
    password=e.get('MYSQL_ROOT_PASSWORD')
    if not password or password.startswith('CHANGE_ME'): raise ValueError('Set MYSQL_ROOT_PASSWORD in .env')
    return password

def connect(port, database=None):
    import pymysql
    return pymysql.connect(host='127.0.0.1',port=int(port),user='root',password=environment(),
        database=database,charset='utf8mb4',autocommit=False,connect_timeout=5,read_timeout=15,
        write_timeout=15)
