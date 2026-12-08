from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from app import service
from app.modules.round_ledger import 导出

api = APIRouter(prefix="/api")


class 开迁体(BaseModel):
    机号: str = "机甲"
    源宿: str | None = None
    对端宿: str | None = None
    袋名: str | None = None
    轮次上限: int | None = None
    旁听: bool = False


class 程号体(BaseModel):
    程号: str | None = None


class 预拷体(BaseModel):
    程号: str | None = None
    带中断: bool | None = None
    欠字节: int | None = None


class 砍半体(BaseModel):
    程号: str | None = None
    证号: str | None = None
    故障注入: str | None = None


class 切轨体(BaseModel):
    程号: str | None = None
    强制: bool = False


@api.get("/健康")
def 健康():
    return {"ok": True, "名": "活迁"}


@api.get("/总览")
def 总览():
    return service.总览()


@api.get("/迁成核")
def 迁成核():
    return service.迁成核()


@api.get("/可切")
def 可切(程号: str | None = None):
    return service.可切(程号=程号)


@api.post("/迁面卸净")
def 迁面卸净():
    return service.迁面卸净()


@api.post("/纳入客机")
def 纳入客机():
    return service.纳入客机()


@api.post("/开迁程")
def 开迁程(body: 开迁体):
    return service.开迁程(body.机号, body.源宿, body.对端宿, body.袋名, body.轮次上限, body.旁听)


@api.post("/抢占开迁")
def 抢占开迁(body: 开迁体):
    return service.抢占开迁(body.机号, body.袋名)


@api.post("/预拷一轮")
def 预拷一轮(body: 预拷体 = 预拷体()):
    return service.预拷一轮(body.程号, body.带中断, body.欠字节)


@api.post("/预拷至上限")
def 预拷至上限(body: 程号体 = 程号体()):
    return service.预拷至上限(body.程号)


@api.post("/砍半")
def 砍半(body: 砍半体 = 砍半体()):
    return service.砍半(body.程号, body.证号, body.故障注入)


@api.post("/砍半证")
def 砍半证(body: 程号体 = 程号体()):
    return service.砍半证查询(body.程号)


@api.post("/追赶一轮")
def 追赶一轮(body: 程号体 = 程号体()):
    return service.追赶一轮(body.程号)


@api.post("/开窗切轨")
def 开窗切轨(body: 切轨体 = 切轨体()):
    return service.开窗切轨(body.程号, body.强制)


@api.post("/对端认领起卷")
def 对端认领起卷(body: 程号体 = 程号体()):
    return service.对端认领起卷(body.程号)


@api.post("/断电恢复")
def 断电恢复(body: 砍半体 = 砍半体()):
    return service.断电恢复(body.程号, body.故障注入)


@api.post("/清残")
def 清残(body: 程号体 = 程号体()):
    return service.清残(body.程号)


@api.post("/缺口补记")
def 缺口补记(body: 程号体 = 程号体()):
    return service.缺口补记(body.程号)


@api.post("/缺口再扫")
def 缺口再扫(body: 程号体 = 程号体()):
    return service.缺口再扫(body.程号)


@api.post("/旁听开迁")
def 旁听开迁(body: 开迁体):
    return service.旁听开迁(body.机号, body.源宿, body.对端宿, body.袋名)


@api.get("/导出砍半世代", response_class=PlainTextResponse)
def 导出砍半世代():
    con = service.connect()
    表 = 导出(con)
    con.close()
    行 = ["程号,轮次,砍半世代,证号"]
    for r in 表:
        行.append(f"{r['程号']},{r['轮次']},{r['砍半世代']},{r['证号']}")
    return PlainTextResponse("\n".join(行) + "\n", media_type="text/csv; charset=utf-8")


@api.post("/零一主链")
def 零一主链():
    return service.零一主链()
