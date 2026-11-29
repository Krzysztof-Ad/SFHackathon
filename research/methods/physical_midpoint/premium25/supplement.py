"""Capture February 1 separately after January 24 lacked an eligible native reference."""
import json
import books
from sfhackathon import connect
from threadpoolctl import threadpool_limits
if __name__=='__main__':
    books.FIRST=books.LAST='2026-02-01'
    books.REG=books.HERE/'supplemental-registration.json'
    if not books.REG.exists():
        with connect(timeout=2,max_retries=0) as c:s=c.get_game_status()
        proof=dict(first=books.FIRST,last=books.LAST,primary_registration=books.sha(books.HERE/'registration.json'),reason='No native reference on January 24. This separate date supplements the count of measured auctions; the January fixed sample remains as originally scheduled.',delivery_at_registration=s['current_round']['delivery_day'],round=s['current_round']['id'],server_time=s['server_time'])
        books.REG.write_text(json.dumps(proof,default=str,indent=2)+'\n')
    with threadpool_limits(limits=1):books.run()
