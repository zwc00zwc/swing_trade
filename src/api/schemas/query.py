from fastapi import Query

Version = Query(default=None, pattern="^[a-f0-9]{32}$")
Page = Query(1, ge=1)
Size = Query(20, ge=1, le=200)
Exchange = Query("", pattern="^(SH|SZ|BJ|)$")
Board = Query("", pattern="^(主板|科创板|创业板|北交所|)$")
