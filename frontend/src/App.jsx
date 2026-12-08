import React, { useCallback, useEffect, useMemo, useState } from "react";

const STAGES = [
  { id: "迁程眉", hint: "开程与客机入档" },
  { id: "客机档", hint: "源侧客机名册" },
  { id: "预拷流水", hint: "页流入轨与砍半" },
  { id: "砍半证", hint: "证号·轮次·世代" },
  { id: "脏页环", hint: "迭代追赶到收敛" },
  { id: "切轨窗", hint: "短窗停机切轨" },
  { id: "认领席", hint: "对端起卷认领" },
  { id: "页差帘", hint: "源对端页账" },
  { id: "五位对拍", hint: "缺位不得可切" },
  { id: "迁成核", hint: "四位同票核对" },
];

async function api(path, opts) {
  const r = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  return r.json();
}

function say(path, r) {
  if (!r) return { text: "无应答", bad: true };
  if (r.ok === false && r.err) return { text: r.err, bad: true };
  if (path === "/迁面卸净") return { text: `迁面已卸净 · 世代 ${r.迁面世代 ?? "—"}` };
  if (path === "/纳入客机") return { text: r.msg || `已纳入客机 ${r.纳入 ?? ""}`.trim() };
  if (path === "/开迁程") return { text: `迁程 ${r.程号} 已开 · 第 1 轮入轨` };
  if (path === "/旁听开迁") return { text: `旁听开迁 · 程 ${r.程号}（只记簿）` };
  if (path === "/预拷一轮" || path === "/预拷至上限") {
    const 末 = r.末轮;
    if (path === "/预拷至上限") {
      return { text: 末 ? `预拷满上限 · 末轮 ${末.轮次} · ${末.态}` : "预拷未满", bad: !r.ok };
    }
    return {
      text: `第 ${r.轮次} 轮 · 实写 ${r.实写字节}/${r.应收字节} · ${r.态}`,
      bad: r.态 === "半截",
    };
  }
  if (path === "/砍半") {
    return {
      text: `砍半证 ${r.证号} · 末轮 ${r.轮次} · 世代 ${r.砍半世代}${r.半截 ? " · 半截待收口" : ""}`,
      bad: !!r.半截,
    };
  }
  if (path === "/断电恢复") {
    return {
      text: r.可切 ? `断电账已收口 · 可切` : `断电账未收口 · ${r.整笔错回滚 || "不可切"}`,
      bad: !r.可切,
    };
  }
  if (path === "/清残") return { text: `半写已清残 · 砍半世代 ${r.砍半世代} 仍可翻` };
  if (path === "/缺口补记") return { text: `缺口单 ${r.缺口号 || "—"} · 轮次 ${r.轮次} · ${r.态}` };
  if (path === "/缺口再扫") return { text: `缺口再扫平 · 轮次 ${r.轮次}` };
  if (path === "/追赶一轮") {
    return {
      text: `第 ${r.迭代} 轮 · 脏页 ${r.脏页数} · ${r.收敛 === "是" ? "已收敛" : "未收敛"}`,
    };
  }
  if (path === "/开窗切轨") return { text: `切轨窗 ${r.窗号} 已合 · 停机 ${r.停机毫秒} ms` };
  if (path === "/对端认领起卷") {
    const pass = r.迁成核?.通过;
    return {
      text: `认领 ${r.席号} · 卷 ${r.对端卷号} · ${pass ? "迁成核通过" : "迁成核未齐"}`,
      bad: !pass,
    };
  }
  if (path === "/零一主链") {
    const pass = r.迁成核?.通过;
    return {
      text: pass ? `主链跑通 · 程 ${r.迁成核?.程号 || r.开迁?.程号 || ""}` : (r.err || "主链未齐"),
      bad: !pass,
    };
  }
  return { text: "已完成", bad: false };
}

function Sheet({ rows, cols }) {
  if (!rows?.length) return <p className="empty">这一站还没有行</p>;
  return (
    <div className="sheet">
      <table>
        <thead>
          <tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>{cols.map((c) => <td key={c}>{String(row[c] ?? "")}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function App() {
  const [stage, setStage] = useState("迁程眉");
  const [data, setData] = useState(null);
  const [flash, setFlash] = useState({ text: "", bad: false });

  const load = useCallback(async () => {
    const d = await api("/总览");
    setData(d);
  }, []);

  useEffect(() => { load(); }, [load]);

  const act = async (path, body) => {
    const r = await api(path, {
      method: "POST",
      body: body ? JSON.stringify(body) : undefined,
    });
    setFlash(say(path, r));
    await load();
  };

  const 核 = data?.迁成核;
  const 闸 = data?.可切;

  const panel = useMemo(() => {
    if (!data) return <p className="empty">加载中…</p>;
    if (stage === "迁程眉") {
      const 当前程 = data.迁程?.[data.迁程.length - 1]?.程号;
      return (
        <>
          <div className={`lightbar ${闸?.迁程眉可切灯 ? "on" : "off"}`}>
            <span className="lamp" />
            <span>{闸?.迁程眉可切灯 ? "可切灯亮 · 证在未砍" : "可切灯灭 · 无证/缺位禁切"}</span>
          </div>
          <div className="ops">
            <button className="primary" onClick={() => act("/迁面卸净")}>迁面卸净</button>
            <button onClick={() => act("/纳入客机")}>纳入客机</button>
            <button onClick={() => act("/开迁程", { 机号: "机甲", 袋名: "bag_pcut_ok" })}>开迁程</button>
            <button onClick={() => act("/旁听开迁", { 机号: "机乙", 袋名: "bag_pcut_ok" })}>旁听开迁</button>
            <button onClick={() => act("/零一主链")}>一键主链</button>
          </div>
          <Sheet rows={data.迁程} cols={["程号", "机号", "源宿", "对端宿", "世代", "态"]} />
        </>
      );
    }
    if (stage === "客机档") {
      return <Sheet rows={data.客机} cols={["机号", "名文", "内存页估", "态"]} />;
    }
    if (stage === "预拷流水") {
      const 当前程 = data.迁程?.[data.迁程.length - 1]?.程号;
      return (
        <>
          <div className="ops">
            <button onClick={() => act("/预拷一轮", { 程号: 当前程 })}>预拷一轮</button>
            <button onClick={() => act("/预拷至上限", { 程号: 当前程 })}>预拷至上限</button>
            <button onClick={() => act("/预拷一轮", { 程号: 当前程, 带中断: true })}>中断一轮</button>
            <button className="warn" onClick={() => act("/砍半", { 程号: 当前程 })}>砍半落证</button>
          </div>
          <Sheet
            rows={data.预拷}
            cols={["流水号", "程号", "轮次", "页数", "应收字节", "实写字节", "态", "砍半世代"]}
          />
        </>
      );
    }
    if (stage === "砍半证") {
      const 当前程 = data.迁程?.[data.迁程.length - 1]?.程号;
      return (
        <>
          <div className="ops">
            <button className="warn" onClick={() => act("/砍半", { 程号: 当前程 })}>砍半落证</button>
            <button onClick={() => act("/砍半", { 程号: 当前程, 故障注入: "半截证" })}>残证注入</button>
            <button onClick={() => act("/清残", { 程号: 当前程 })}>半写清残</button>
            <button className="primary" onClick={() => act("/断电恢复", { 程号: 当前程 })}>断电恢复</button>
            <a className="link" href="/api/导出砍半世代" target="_blank" rel="noreferrer">导出砍半世代 csv</a>
          </div>
          <Sheet rows={data.砍半证} cols={["证号", "程号", "轮次", "砍半世代", "态", "源宿", "目标宿"]} />
        </>
      );
    }
    if (stage === "脏页环") {
      return (
        <>
          <div className="ops">
            <button className="primary" onClick={() => act("/追赶一轮", {})}>追赶一轮</button>
          </div>
          <Sheet rows={data.脏页} cols={["环号", "程号", "迭代", "脏页数", "收敛"]} />
        </>
      );
    }
    if (stage === "切轨窗") {
      return (
        <>
          <div className="ops">
            <button
              className={`primary ${闸?.迁程眉可切灯 ? "" : "locked"}`}
              onClick={() => act("/开窗切轨", {})}
            >开窗切轨</button>
            <button className="warn" onClick={() => act("/开窗切轨", { 强制: true })}>无证强切（应红）</button>
          </div>
          <Sheet rows={data.切轨} cols={["窗号", "程号", "停机毫秒", "态"]} />
        </>
      );
    }
    if (stage === "认领席") {
      return (
        <>
          <div className="ops">
            <button className="primary" onClick={() => act("/对端认领起卷", {})}>对端认领起卷</button>
          </div>
          <Sheet rows={data.认领} cols={["席号", "程号", "对端卷号", "态"]} />
        </>
      );
    }
    if (stage === "页差帘") {
      return <Sheet rows={data.页差} cols={["帘号", "程号", "源页账", "对端页账", "差数"]} />;
    }
    if (stage === "五位对拍") {
      if (!闸) return <p className="empty">尚无迁程可对拍</p>;
      const 五位 = [
        ["预拷末轮", 闸.预拷末轮 ? `第 ${闸.预拷末轮.轮次} 轮 · ${闸.预拷末轮.态}` : "缺位"],
        ["迁程态", 闸.迁程态 || "缺位"],
        ["认领空席", `${闸.认领空席} 席`],
        ["迁程眉可切灯", 闸.迁程眉可切灯 ? "亮" : "灭"],
        ["砍半证", 闸.砍半证?.证号 || "缺位"],
      ];
      return (
        <>
          <p className={`verdict ${闸.可切 ? "pass" : "fail"}`}>
            {闸.可切 ? "五处齐 · 可切" : `不可切 · ${闸.原因 || "缺位"}`}
          </p>
          <div className="meter five">
            {五位.map(([k, v]) => {
              const 缺 = v === "缺位" || (k === "迁程眉可切灯" && v === "灭");
              return (
                <div className="cell" key={k}>
                  <strong>{k}</strong>
                  <span className={缺 ? "fail" : "pass"}>{v}</span>
                </div>
              );
            })}
          </div>
          <div className="pins">
            {Object.entries(闸.四钉 || {}).map(([k, v]) => (
              <span key={k} className={`pin ${v ? "on" : "off"}`}>{k} {v ? "✓" : "✗"}</span>
            ))}
          </div>
        </>
      );
    }
    if (stage === "迁成核") {
      return (
        <>
          <p className={`verdict ${核?.通过 ? "pass" : "fail"}`}>
            {核?.通过 ? "核对通过" : `未通过 · ${核?.原因 || "迁程未齐"}`}
          </p>
          <div className="meter">
            {[
              ["预拷已入", 核?.预拷已入],
              ["追赶收敛", 核?.追赶收敛],
              ["切轨已合", 核?.切轨已合],
              ["对端已起", 核?.对端已起],
              ["砍半证有", 核?.砍半证有],
              ["轮证对得上", 核?.轮证对得上],
            ].map(([k, v]) => (
              <div className="cell" key={k}>
                <strong>{k}</strong>
                <span className={v ? "pass" : "fail"}>{v ? "是" : "否"}</span>
              </div>
            ))}
          </div>
          <p className="hintline">末轮号 {核?.末轮号 ?? "—"} · 导出四列：程号、轮次、砍半世代、证号</p>
        </>
      );
    }
    return null;
  }, [stage, data, 核, 闸]);

  return (
    <div className="app">
      <aside className="hero">
        <h1 className="brand">活迁</h1>
        <p className="lead">预拷入轨，脏页追赶，短窗切轨，对端起卷。迁程与页账同票可核。</p>
        <nav className="spine" aria-label="迁程站点">
          {STAGES.map((s) => (
            <button
              key={s.id}
              type="button"
              className={s.id === stage ? "active" : ""}
              onClick={() => setStage(s.id)}
            >
              {s.id}
              <span className="hint">{s.hint}</span>
            </button>
          ))}
        </nav>
      </aside>
      <main className="work">
        <div className="work-head">
          <h2>{stage}</h2>
        </div>
        {flash.text ? (
          <p className={`flash${flash.bad ? " bad" : ""}`}>{flash.text}</p>
        ) : (
          <p className="flash" />
        )}
        {panel}
      </main>
    </div>
  );
}
