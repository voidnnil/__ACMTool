import sqlite3
import time
from libs import database, LuoguSdk

def create_user(uid: str):
    with sqlite3.connect("datebase/practice.db") as con:
        CREATE_TABLE = '''
create table if not exists ?
(id int primary key, content text, time int);'''
        cs = conn.cursor(CREATE_TABLE, uid)
        con.commit()


print(database.get_info_and_passedproblems("898989"))
print(time.strftime("%Y%m%d"))