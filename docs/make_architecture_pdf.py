"""構成図PDFを生成する（HTML/SVG → Edgeヘッドレス印刷）。

使い方: python docs/make_architecture_pdf.py
出力  : docs/architecture.html / docs/architecture.pdf
"""

from __future__ import annotations

import base64
import subprocess
import sys
import urllib.request
import zipfile
from html import escape
from pathlib import Path

DOCS = Path(__file__).resolve().parent
HTML_PATH = DOCS / "architecture.html"
PDF_PATH = DOCS / "architecture.pdf"
EDGE_CANDIDATES = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]
AS_OF = "2026-12-20 時点"

# ---------------------------------------------------------------------------
# SVG 部品
# ---------------------------------------------------------------------------
C = {
    "aws": "#232F3E",
    "prod": "#E7711B",
    "boot": "#1E8E3E",
    "vpc": "#8C4FFF",
    "az": "#147EBA",
    "alb": "#8C4FFF",
    "ecs": "#ED7100",
    "ddb": "#3F48CC",
    "ecr": "#D45B07",
    "s3": "#3F8624",
    "iam": "#DD344C",
    "bud": "#01857A",
    "cw": "#E7157B",
    "gh": "#24292F",
    "sg": "#D13212",
}


def rect(x, y, w, h, stroke, fill="#fff", dash=False, rx=8, sw=1.6):
    d = ' stroke-dasharray="7 5"' if dash else ""
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>'
    )


def text(x, y, s, size=12, color="#222", weight="normal", anchor="middle"):
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
        f'font-weight="{weight}" text-anchor="{anchor}">{escape(s)}</text>'
    )


def card(x, y, w, h, color, title, lines=(), title_size=14, line_size=11):
    """色付き上帯つきのサービスカード"""
    out = [
        rect(x, y, w, h, color, "#fff", sw=1.8),
        f'<rect x="{x}" y="{y}" width="{w}" height="6" rx="3" fill="{color}"/>',
    ]
    total = title_size + len(lines) * (line_size + 4)
    cy = y + (h - total) / 2 + title_size + 2
    out.append(text(x + w / 2, cy, title, title_size, color, "bold"))
    for i, ln in enumerate(lines):
        out.append(text(x + w / 2, cy + (i + 1) * (line_size + 4) + 1, ln, line_size, "#333"))
    return "".join(out)


def label(x, y, s, color, size=12, anchor="start", weight="bold"):
    return text(x, y, s, size, color, weight, anchor)


def arrow(points, color="#444", dash=False, sw=2.0, both=False):
    pts = " ".join(f"{x},{y}" for x, y in points)
    d = ' stroke-dasharray="6 4"' if dash else ""
    start = ' marker-start="url(#arrS)"' if both else ""
    return (
        f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{sw}"{d} '
        f'marker-end="url(#arr)"{start}/>'
    )


def pill(x, y, s, color="#444", size=10.5):
    w = len(s) * size * 0.95 + 14
    return (
        f'<rect x="{x - w / 2}" y="{y - size - 3}" width="{w}" height="{size + 9}" rx="{(size + 9) / 2}" '
        f'fill="#fff" stroke="{color}" stroke-width="1"/>' + text(x, y + 1, s, size, color)
    )


DEFS = """<defs>
<marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
<path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker>
<marker id="arrS" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
<path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker>
</defs>"""


# ---------------------------------------------------------------------------
# AWS 公式アーキテクチャアイコン（https://aws.amazon.com/architecture/icons/）
# 構成図作成のためにAWSが提供する素材。改変せずに使用し、素材自体はリポジトリに含めない
# （docs/vendor/ は gitignore。無ければ初回実行時にダウンロード）。
# ---------------------------------------------------------------------------
ICON_ZIP = DOCS / "vendor" / "aws-architecture-icons.zip"
ICON_ZIP_URL = (
    "https://d1.awsstatic.com/onedam/marketing-channels/website/public/shared/architecture-icon-release/"
    "Icon-package_07312026.5846e92413caa21490223536cc97f1269e44fa92.zip"
)
ICON_FILES = {
    "cloud": "Architecture-Group-Icons_07312026/AWS-Cloud-logo_32.svg",
    "region": "Architecture-Group-Icons_07312026/Region_32.svg",
    "vpc": "Architecture-Group-Icons_07312026/Virtual-private-cloud-VPC_32.svg",
    "subnet": "Architecture-Group-Icons_07312026/Public-subnet_32.svg",
    "alb": "Architecture-Service-Icons_07312026/Arch_Networking-Content-Delivery/48/Arch_Elastic-Load-Balancing_48.svg",
    "fargate": "Architecture-Service-Icons_07312026/Arch_Containers/48/Arch_AWS-Fargate_48.svg",
    "ecs": "Architecture-Service-Icons_07312026/Arch_Containers/48/Arch_Amazon-Elastic-Container-Service_48.svg",
    "ecr": "Architecture-Service-Icons_07312026/Arch_Containers/48/Arch_Amazon-Elastic-Container-Registry_48.svg",
    "ddb": "Architecture-Service-Icons_07312026/Arch_Databases/48/Arch_Amazon-DynamoDB_48.svg",
    "s3": "Architecture-Service-Icons_07312026/Arch_Storage/48/Arch_Amazon-Simple-Storage-Service_48.svg",
    "iam": "Architecture-Service-Icons_07312026/Arch_Security-Identity/48/Arch_AWS-Identity-and-Access-Management_48.svg",
    "budgets": "Architecture-Service-Icons_07312026/Arch_Cloud-Financial-Management/48/Arch_AWS-Budgets_48.svg",
    "cw": "Architecture-Service-Icons_07312026/Arch_Management-Tools/48/Arch_Amazon-CloudWatch_48.svg",
    "igw": "Resource-Icons_07312026/Res_Networking-Content-Delivery/Res_Amazon-VPC_Internet-Gateway_48.svg",
    "users": "Resource-Icons_07312026/Res_General-Icons/Res_48_Light/Res_Users_48_Light.svg",
    "git": "Resource-Icons_07312026/Res_General-Icons/Res_48_Light/Res_Git-Repository_48_Light.svg",
    "eb": "Architecture-Service-Icons_07312026/Arch_Application-Integration/48/Arch_Amazon-EventBridge_48.svg",
    "cb": "Architecture-Service-Icons_07312026/Arch_Developer-Tools/48/Arch_AWS-CodeBuild_48.svg",
    "sns": "Architecture-Service-Icons_07312026/Arch_Application-Integration/48/Arch_Amazon-Simple-Notification-Service_48.svg",
}
_ICONS: dict[str, str] = {}


def load_icons() -> None:
    if not ICON_ZIP.exists():
        ICON_ZIP.parent.mkdir(parents=True, exist_ok=True)
        print("AWSアイコンをダウンロード中…")
        urllib.request.urlretrieve(ICON_ZIP_URL, ICON_ZIP)
    with zipfile.ZipFile(ICON_ZIP) as z:
        for key, name in ICON_FILES.items():
            _ICONS[key] = "data:image/svg+xml;base64," + base64.b64encode(z.read(name)).decode()


def icon(key, x, y, size=48):
    return f'<image href="{_ICONS[key]}" x="{x}" y="{y}" width="{size}" height="{size}"/>'


def group(x, y, w, h, key, title, stroke, fill="none", dash=False, title_color=None, size=13):
    """AWS流のグループ枠：左上に正方形アイコン＋見出し"""
    return (
        rect(x, y, w, h, stroke, fill, dash=dash, rx=0, sw=1.6)
        + icon(key, x, y, 30)
        + text(x + 38, y + 20, title, size, title_color or stroke, "bold", "start")
    )


def node(key, cx, y, title, lines=(), size=52, color="#232F3E", line_size=10.5):
    """アイコン＋下に見出しと説明（中央揃え）"""
    out = [icon(key, cx - size / 2, y, size)]
    ty = y + size + 16
    out.append(text(cx, ty, title, 12.5, color, "bold"))
    for i, ln in enumerate(lines):
        out.append(text(cx, ty + (i + 1) * (line_size + 4), ln, line_size, "#333"))
    return "".join(out)


def side(key, x, y, title, lines=(), size=48, color="#232F3E", line_size=10.2):
    """アイコン＋右に見出しと説明（左揃え）"""
    out = [icon(key, x, y, size)]
    tx = x + size + 12
    out.append(text(tx, y + 15, title, 12.5, color, "bold", "start"))
    for i, ln in enumerate(lines):
        out.append(text(tx, y + 15 + (i + 1) * (line_size + 4), ln, line_size, "#333", anchor="start"))
    return "".join(out)


def layer_tag(x, y, s, color):
    w = len(s) * 11.2 + 16
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="20" rx="10" fill="{color}"/>'
        + text(x + w / 2, y + 14.5, s, 11, "#fff", "bold")
    )


def page1_svg() -> str:
    s = ['<svg viewBox="0 0 1400 730" xmlns="http://www.w3.org/2000/svg" class="diagram">', DEFS]

    # --- 外側の利用者・GitHub ---
    s.append(node("users", 70, 326, "利用者", ["ブラウザで電卓を使う"], 60))
    s.append(node("git", 70, 556, "GitHub Actions", ["自動テスト・デプロイ", "（PRでは plan を表示）"], 56))

    # --- AWS Cloud ＞ Region ---
    s.append(group(160, 22, 1230, 668, "cloud", "AWS Cloud", "#232F3E", "#FFFFFF", size=14))
    s.append(group(176, 66, 1198, 608, "region", "東京リージョン（ap-northeast-1）", "#00A4A6", dash=True, size=13))

    # --- prod層 ---
    s.append(rect(192, 108, 598, 552, C["prod"], "#FFF9F3", dash=True, rx=6))
    s.append(layer_tag(204, 116, "prod層：使う時だけ作る（毎晩0時に自動削除）", C["prod"]))

    # VPC
    s.append(group(212, 146, 562, 410, "vpc", "VPC 10.0.0.0/16", "#8C4FFF", "#FFFFFF"))

    # サブネット（AZごと）
    subs = [(186, "a", "10.0.0.0/24", "①", "通常 Fargate（安定稼働の保険）"),
            (372, "c", "10.0.1.0/24", "②", "Fargate Spot（最大約7割引き）")]
    for sy, az, cidr, no, kind in subs:
        s.append(group(372, sy, 388, 172, "subnet", f"パブリックサブネット（AZ-{az}）{cidr}", "#7AA116", "#F2F6E8", size=11.5))
        s.append(rect(470, sy + 44, 276, 108, C["sg"], "none", dash=True, rx=4, sw=1.2))
        s.append(side("fargate", 484, sy + 58, f"Fargate タスク{no}", [kind, "FastAPI ：ポート8000", "0.25 vCPU ／ 0.5 GB"], 54, "#ED7100"))
        s.append(text(742, sy + 165, "SG：8000番は ALB からのみ", 9.5, C["sg"], anchor="end"))

    # IGW と ALB（ALBは2つのサブネットにまたがって配置）
    s.append(icon("igw", 188, 334, 48))
    s.append('<rect x="176" y="387" width="72" height="30" fill="#fff"/>')
    s.append(text(212, 399, "Internet", 10, "#8C4FFF", "bold"))
    s.append(text(212, 412, "Gateway", 10, "#8C4FFF", "bold"))
    s.append(rect(254, 318, 96, 132, C["sg"], "none", dash=True, rx=4, sw=1.2))
    s.append(node("alb", 302, 328, "ALB", ["HTTP :80", "/health で監視"], 56, "#8C4FFF", 9.5))
    s.append(text(302, 466, "SG：80/443 公開", 9.5, C["sg"]))

    # ECS（VPCの外・prod層の中）
    s.append(side("ecs", 222, 578, "Amazon ECS", ["タスクの起動・入替え・", "落ちたら自動で再起動"], 48, "#ED7100"))

    # --- bootstrap層 ---
    s.append(rect(806, 108, 554, 552, C["boot"], "#F4FBF6", dash=True, rx=6))
    s.append(layer_tag(818, 116, "bootstrap層：常設（壊さない）", C["boot"]))
    # 左の列：データ・置き場
    bx = 822
    s.append(side("ecr", bx, 150, "Amazon ECR", ["イメージ置き場（上書き禁止）", "最新10個・脆弱性スキャン"]))
    s.append(side("ddb", bx, 238, "Amazon DynamoDB", ["計算履歴テーブル", "30日で自動削除・復元可"]))
    s.append(side("s3", bx, 340, "Amazon S3", ["Terraform の台帳", "（prod・bootstrap 両方）"]))
    s.append(side("cw", bx, 476, "CloudWatch Logs", ["アプリのログ（7日保存）", "prod を消しても残る"], 48, "#E7157B"))
    s.append(side("budgets", bx, 576, "AWS Budgets", ["月 $10 の予算アラート"]))
    # 右の列：夜間の自動削除＋権限
    nx = 1100
    s.append(rect(1088, 146, 260, 304, C["boot"], "#FFFFFF", dash=True, rx=4, sw=1.2))
    s.append(text(1100, 164, "夜間の自動削除（毎晩0時 JST）", 11.5, C["boot"], "bold", "start"))
    s.append(side("eb", nx, 178, "EventBridge Scheduler", ["AWS のタイマー"], 48, "#E7157B"))
    s.append(side("cb", nx, 278, "AWS CodeBuild", ["terraform destroy を実行", "（使い捨てのパソコン）"], 48, "#E7157B"))
    s.append(side("sns", nx, 378, "Amazon SNS", ["失敗したらメールで通知"], 48, "#E7157B"))
    s.append(arrow([(nx + 24, 226), (nx + 24, 276)], C["boot"]))
    s.append(pill(nx + 24, 251, "起動", C["boot"], 9.5))
    s.append(arrow([(nx + 24, 326), (nx + 24, 376)], C["cw"], dash=True))
    s.append(pill(nx + 24, 351, "失敗時", C["cw"], 9.5))
    s.append(side("iam", nx, 488, "AWS IAM（ロール6種）", ["ECS 実行／タスク", "GitHub：デプロイ／plan(見るだけ)", "夜間削除／Scheduler 用", "OIDC：main のみ信頼"]))

    # --- 矢印 ---
    s.append(arrow([(100, 358), (188, 358)], "#232F3E"))
    s.append(pill(144, 346, "HTTP", "#232F3E", 9.5))
    s.append(arrow([(236, 358), (274, 358)], "#232F3E"))
    # ALB → 各タスク
    s.append(f'<polyline points="330,358 361,358" fill="none" stroke="{C["alb"]}" stroke-width="2"/>')
    s.append(arrow([(361, 358), (361, 274), (484, 274)], C["alb"]))
    s.append(arrow([(361, 358), (361, 460), (484, 460)], C["alb"]))
    s.append(pill(427, 274, ":8000", C["alb"], 9.5))
    s.append(pill(427, 460, ":8000", C["alb"], 9.5))
    # タスク ⇄ DynamoDB
    s.append(f'<polyline points="746,274 792,274" fill="none" stroke="{C["ddb"]}" stroke-width="2"/>')
    s.append(arrow([(746, 460), (792, 460), (792, 262), (822, 262)], C["ddb"], both=True))
    s.append(pill(792, 372, "履歴の保存・取得", C["ddb"], 9.5))
    # ECR → タスク
    s.append(arrow([(822, 174), (735, 174), (735, 230)], C["ecr"], dash=True))
    s.append(pill(760, 174, "イメージ取得", C["ecr"], 9.5))
    # タスク → Logs（bootstrap層）
    s.append(arrow([(746, 500), (822, 500)], C["cw"], dash=True))
    s.append(pill(772, 500, "ログ", C["cw"], 9.5))
    # CodeBuild → prod層（夜間 destroy）
    s.append(arrow([(nx, 302), (1078, 302), (1078, 94), (700, 94), (700, 106)], "#555", dash=True, sw=2.2))
    s.append(pill(890, 94, "毎晩 terraform destroy ＝ prod層をまるごと削除", "#555", 9.5))
    # ECS → タスク（管理）
    s.append(arrow([(246, 578), (246, 566), (440, 566), (440, 500), (470, 500)], C["ecs"], dash=True))
    s.append(pill(340, 566, "起動・管理", C["ecs"], 9.5))
    # GitHub → IAM（OIDC）
    s.append(arrow([(70, 666), (70, 712), (nx + 24, 712), (nx + 24, 538)], "#24292F", dash=True, sw=2.2))
    s.append(pill(600, 712, "OIDC＝鍵なしでデプロイ用ロールを一時的に借りる → ECRへpush・terraform apply（PRでは見るだけのロールで plan）", "#24292F", 10))

    s.append("</svg>")
    return "".join(s)


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------
CSS = """
@page { size: A4 landscape; margin: 9mm 11mm; }
* { box-sizing: border-box; }
body { margin: 0; font-family: 'BIZ UDPGothic', 'Yu Gothic', 'Meiryo', sans-serif; color: #222; }
.page { height: 191mm; display: flex; flex-direction: column; page-break-after: always; overflow: hidden; }
.page:last-child { page-break-after: auto; }
header { display: flex; align-items: baseline; justify-content: space-between; border-bottom: 2.5px solid #232F3E; padding-bottom: 2mm; margin-bottom: 3mm; }
header h1 { font-size: 17pt; margin: 0; }
header h1 small { font-size: 10.5pt; color: #666; font-weight: normal; margin-left: 4mm; }
header .meta { font-size: 8.5pt; color: #666; text-align: right; }
.diagram { display: block; width: 100%; max-height: 165mm; margin: 0 auto; }
.notes { font-size: 8.5pt; color: #444; margin-top: 1.5mm; display: flex; gap: 6mm; }
.notes span b { color: #222; }
/* page 2 */
.branch { display: flex; align-items: center; gap: 3mm; font-size: 10pt; margin: 0 0 3mm 2mm; }
.branch .b { border: 1.5px solid #555; border-radius: 4mm; padding: 1mm 4mm; font-weight: bold; background: #fafafa; }
.branch .to { color: #888; font-size: 9pt; }
.lane { display: flex; border: 1.5px solid #ccc; border-radius: 3mm; margin-bottom: 3mm; overflow: hidden; }
.lane .head { width: 50mm; flex: none; padding: 3mm; color: #fff; }
.lane .head h2 { font-size: 13pt; margin: 0 0 1.5mm; }
.lane .head p { font-size: 8.5pt; margin: 0; line-height: 1.45; }
.lane .flow { flex: 1; display: flex; align-items: stretch; gap: 0; padding: 3mm; background: #fcfcfc; }
.job { border: 1.5px solid #bbb; border-radius: 2.5mm; background: #fff; padding: 2mm 3mm; font-size: 9pt; flex: 1; }
.job h3 { font-size: 10pt; margin: 0 0 1.2mm; }
.job ol, .job ul { margin: 0; padding-left: 4.5mm; line-height: 1.5; }
.job .tag { display: inline-block; font-size: 7.5pt; padding: 0 1.8mm; border-radius: 2mm; background: #eee; color: #555; margin-left: 1mm; }
.arrow { flex: none; width: 8mm; display: flex; align-items: center; justify-content: center; font-size: 15pt; color: #888; }
.par { flex: none; width: 4mm; }
.ci .head { background: #147EBA; } .cd .head { background: #E7711B; } .ds .head { background: #555; }
.result { font-size: 8.5pt; margin-top: 1.2mm; color: #1E8E3E; font-weight: bold; }
/* page 3 */
.cols { display: flex; gap: 5mm; flex: 1; }
table { border-collapse: collapse; font-size: 8.6pt; width: 100%; }
th, td { border: 1px solid #ccc; padding: 1.1mm 2mm; vertical-align: top; line-height: 1.4; }
th { background: #232F3E; color: #fff; font-weight: bold; }
td.layer { font-weight: bold; text-align: center; vertical-align: middle; width: 22mm; }
td.prod { background: #FFF3E8; color: #B45309; } td.boot { background: #EAF7EE; color: #1E6E33; }
td.svc { font-weight: bold; white-space: nowrap; }
.ti { width: 5.2mm; height: 5.2mm; vertical-align: middle; margin-right: 1.5mm; display: inline-block; }
.box { border: 1.5px solid #ccc; border-radius: 2.5mm; padding: 2mm 3mm; margin-bottom: 3mm; font-size: 8.8pt; }
.box h3 { font-size: 10.5pt; margin: 0 0 1.2mm; }
.box ul { margin: 0; padding-left: 4.5mm; line-height: 1.5; }
.box.sec { border-color: #DD344C; } .box.sec h3 { color: #DD344C; }
.box.cost { border-color: #1E8E3E; } .box.cost h3 { color: #1E8E3E; }
.box.lim { border-color: #E7711B; } .box.lim h3 { color: #B45309; }
.box.word { border-color: #8C4FFF; } .box.word h3 { color: #6B35D9; }
"""


def header(title: str, sub: str) -> str:
    return (
        f"<header><h1>{escape(title)}<small>{escape(sub)}</small></h1>"
        f'<div class="meta">AWS電卓サンプル（aws-calculator）<br>{AS_OF}</div></header>'
    )


def page1() -> str:
    return f"""<section class="page">
{header("① AWS 構成図", "本番環境（prod）で何がどう繋がっているか")}
{page1_svg()}
<div class="notes">
<span><b>AZ</b>＝同じ地域内の別々のデータセンター群 ／ <b>実線</b>＝利用者の通信・データの流れ ／ <b>点線</b>＝管理・運用の流れ ／ <b style="color:#D13212">赤点線</b>＝セキュリティグループ（通信の許可ルール）</span>
<span>※タスクはパブリックIPを持ち、IGW経由で ECR・DynamoDB に接続（NAT Gateway＝月額の固定費がかかる中継装置を省略）</span>
</div>
</section>"""


def page2() -> str:
    return f"""<section class="page">
{header("② CI/CD の流れ", "GitHub への push から本番反映・課金停止まで")}
<div class="branch"><span class="b">feature/**</span><span class="to">── PR →</span><span class="b">develop</span>
<span class="to">── PR・マージ →</span><span class="b" style="border-color:#E7711B;color:#B45309">main</span>
<span class="to" style="margin-left:4mm">（main に入った瞬間に本番へ自動デプロイ）</span></div>

<div class="lane ci"><div class="head"><h2>CI（確認だけ）</h2>
<p>develop・feature/** への push<br>develop・main への PR<br><b>変更はしない（main への PR だけ plan で覗く）</b></p></div>
<div class="flow">
<div class="job"><h3>unit-test</h3><ol><li>ruff（書き方チェック）</li><li>pytest（単体テスト41件）</li></ol></div><div class="par"></div>
<div class="job"><h3>terraform-check</h3><ol><li>terraform fmt（書式）</li><li>terraform validate（文法）</li></ol></div><div class="par"></div>
<div class="job"><h3>terraform-plan<span class="tag">main への PR のみ</span></h3><ol><li>見るだけのロールで AWS へ</li><li>本番への変更予定を PR に表示</li></ol></div><div class="par"></div>
<div class="job"><h3>docker-build</h3><ol><li>イメージを作れるか確認<span class="tag">push しない</span></li></ol></div>
</div></div>

<div class="lane cd"><div class="head"><h2>Deploy（本番反映）</h2>
<p>main への push で自動実行<br>3つのジョブを順番に実行<br>ブラウザテスト失敗なら自動で元に戻す</p></div>
<div class="flow">
<div class="job" style="flex:0.7"><h3>① unit-test</h3><ul><li>pytest</li></ul></div><div class="arrow">➜</div>
<div class="job" style="flex:2"><h3>② deploy</h3><ol>
<li>OIDC で AWS にログイン（鍵なし・main のみ許可）</li>
<li>ECR にログイン</li>
<li>イメージを作って ECR へ push<span class="tag">タグ＝コミットID・上書き禁止</span></li>
<li>terraform init<span class="tag">台帳＝S3</span></li>
<li>今動いている版を控える（戻し先）</li>
<li>terraform apply ＝ prod層を作成・更新</li>
<li>アプリの URL を出力</li></ol></div><div class="arrow">➜</div>
<div class="job" style="flex:1.3"><h3>③ e2e-test</h3><ol>
<li>/health が応答するまで待つ（最大約5分）</li>
<li>Selenium で実際にブラウザ操作して計算・履歴を確認</li></ol>
<div class="result">✔ ここまで通れば「公開完了」</div>
<div class="result" style="color:#D13212">✘ 失敗したら控えた版へ自動ロールバック</div></div>
</div></div>

<div class="lane ds"><div class="head"><h2>Destroy（課金停止）</h2>
<p><b>毎晩 0時（日本時間）に AWS 側で自動実行</b><br>＋ GitHub の手動ボタンでも実行可</p></div>
<div class="flow">
<div class="job"><h3>EventBridge Scheduler</h3><ul><li>毎晩 0:00 に起動</li><li>GitHub の設定に左右されない</li></ul></div><div class="arrow">➜</div>
<div class="job"><h3>CodeBuild</h3><ul><li>main のコードを取得</li><li>デプロイ用と同じ範囲の権限</li></ul></div><div class="arrow">➜</div>
<div class="job" style="flex:1.6"><h3>terraform destroy</h3><ul>
<li><b>prod層だけ</b>削除（VPC・ALB・ECS）</li>
<li>bootstrap層（ECR・DynamoDB・ログ・S3・IAM・予算）は残る</li>
<li>失敗したら SNS でメール通知</li></ul>
<div class="result">→ 次に main へ push すれば数分で復活</div></div>
</div></div>
</section>"""


ROW_ICONS = {
    "VPC": "vpc", "ALB": "alb", "ECS Fargate": "fargate", "CloudWatch Logs": "cw", "ECR": "ecr",
    "DynamoDB": "ddb", "S3": "s3", "IAM ロール ×6": "iam", "OIDC プロバイダ": "iam", "Budgets": "budgets",
    "EventBridge Scheduler": "eb", "CodeBuild": "cb", "SNS": "sns",
}

ROWS = [
    ("prod", "VPC", "専用ネットワーク", "10.0.0.0/16。2つのAZにサブネット（/24×2）。NAT なし"),
    ("prod", "ALB", "入口・2台への振り分け", "HTTP:80。証明書を指定すれば HTTPS:443＋80→443 自動転送。/health で死活監視"),
    ("prod", "ECS Fargate", "アプリ（FastAPI）を動かす", "2タスク（0.25vCPU／0.5GB）。1台は通常、残りは Spot。ポート8000"),
    ("prod", "セキュリティグループ", "通信の許可ルール", "ALB：80/443 を公開 ／ タスク：8000 を ALB からのみ"),
    ("boot", "ECR", "コンテナイメージ置き場", "同じタグの上書き禁止。最新10個を保持。push 時に脆弱性スキャン"),
    ("boot", "DynamoDB", "計算履歴の保存", "使った分だけ課金。30日で自動削除（TTL）。過去35日の任意時点に復元可（PITR）"),
    ("boot", "CloudWatch Logs", "ログ", "アプリ・夜間削除のログ。7日で自動削除。prod を消しても残る"),
    ("boot", "S3", "Terraform の台帳", "prod層・bootstrap層の両方。暗号化・バージョン管理・公開ブロック"),
    ("boot", "IAM ロール ×6", "権限（社員証）", "ECS実行／ECSタスク／GitHubデプロイ（必要な操作だけ）／GitHub plan（見るだけ）／夜間削除／Scheduler"),
    ("boot", "OIDC プロバイダ", "GitHub を信頼する設定", "デプロイは main ブランチから、plan は main への PR からのみ許可"),
    ("boot", "EventBridge Scheduler", "夜間のタイマー", "毎晩 0:00（日本時間）に CodeBuild を起動"),
    ("boot", "CodeBuild", "夜間削除の実行役", "main のコードで terraform destroy"),
    ("boot", "SNS", "通知", "夜間削除が失敗したらメール"),
    ("boot", "Budgets", "予算アラート", "月 $10。80%超過・100%超過見込みでメール"),
]


def page3() -> str:
    rows = []
    prev = None
    counts = {k: sum(1 for r in ROWS if r[0] == k) for k in ("prod", "boot")}
    for layer, svc, role, conf in ROWS:
        cell = ""
        if layer != prev:
            name = "prod層<br>（使う時だけ）" if layer == "prod" else "bootstrap層<br>（常設）"
            cell = f'<td class="layer {layer}" rowspan="{counts[layer]}">{name}</td>'
            prev = layer
        ic = ROW_ICONS.get(svc)
        img = f'<img src="{_ICONS[ic]}" class="ti">' if ic else '<span class="ti"></span>'
        rows.append(f'<tr>{cell}<td class="svc">{img}{escape(svc)}</td><td>{escape(role)}</td><td>{escape(conf)}</td></tr>')
    return f"""<section class="page">
{header("③ 構成要素と設計のポイント", "何を・なぜ・どう設定しているか")}
<div class="cols">
<div style="flex:1.45">
<table><tr><th>層</th><th>サービス</th><th>役割</th><th>主な設定</th></tr>{''.join(rows)}</table>
</div>
<div style="flex:1">
<div class="box sec"><h3>🔒 セキュリティ</h3><ul>
<li>AWSの長期アクセスキーを GitHub に置かない（OIDC）</li>
<li>デプロイできるのは main ブランチだけ。PR の plan は見るだけのロール</li>
<li>デプロイ用ロールは電卓の構築・削除に必要な操作だけ（IAM 作成・データ読取・東京以外は不可）</li>
<li>アプリは DynamoDB の履歴テーブルにしか触れない（最小権限）</li>
<li>タスクへは ALB 経由でしか届かない</li></ul></div>
<div class="box cost"><h3>💰 コスト対策</h3><ul>
<li>NAT Gateway を使わない（固定費の削減）</li>
<li>2台のうち1台を Fargate Spot に</li>
<li>毎晩0時に prod層を自動削除＝使う時だけ課金</li>
<li>DynamoDB は使った分だけ・履歴は30日・ログは7日・イメージは10個まで</li>
<li>月$10 の予算アラートで使いすぎを早期に検知</li></ul></div>
<div class="box lim"><h3>⚠ 現状の制約・今後の拡張</h3><ul>
<li>独自ドメイン・証明書は未設定のため <b>HTTP のみ</b>（ACM証明書を渡せば HTTPS 化）</li>
<li>環境は prod のみ。dev／staging は変数の追加で増やせる設計</li>
<li>自動削除されるため、毎朝の初回は再デプロイが必要</li>
<li>WAF・レート制限は予算外のため未導入。夜間タイマー自体が動かない場合の検知は未対応</li></ul></div>
<div class="box word"><h3>用語ミニ辞典</h3><ul>
<li><b>AZ</b>＝同じ地域内の別々のデータセンター群。片方が止まってももう片方で動き続ける</li>
<li><b>Fargate</b>＝サーバーの管理なしでコンテナ（アプリの箱）を動かす仕組み。<b>Spot</b>＝AWSの余り枠を安く使う代わりに中断されることがある</li>
<li><b>Terraform</b>＝AWSの構成をコードで書き、同じ環境を何度でも作り直せるツール（IaC）</li>
<li><b>OIDC</b>＝GitHubの「身元証明書」でAWSにログインする方式。漏れると危険な長期の鍵を置かない</li></ul></div>
</div></div>
</section>"""


def build_html() -> str:
    return f"""<!doctype html><html lang="ja"><head><meta charset="utf-8">
<title>AWS電卓サンプル 構成図</title><style>{CSS}</style></head>
<body>{page1()}{page2()}{page3()}</body></html>"""


def main() -> int:
    load_icons()
    HTML_PATH.write_text(build_html(), encoding="utf-8")
    edge = next((p for p in EDGE_CANDIDATES if p.exists()), None)
    if edge is None:
        print("Edge が見つかりません。architecture.html をブラウザで開いて PDF 印刷してください。")
        return 1
    subprocess.run(
        [str(edge), "--headless", "--disable-gpu", "--no-pdf-header-footer",
         f"--print-to-pdf={PDF_PATH}", HTML_PATH.as_uri()],
        check=True, capture_output=True, timeout=120,
    )
    print(f"OK: {PDF_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
