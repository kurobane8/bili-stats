# B站 UP 主数据看板（GitHub 版）

GitHub 每小时自动抓取一次 B 站账号的粉丝、视频和动态数据，网站用 GitHub Pages 免费发布，浏览器直接打开。
默认统计「地平线行者官方账号」（UID 3747547713638040）。不用装任何软件，电脑也不用开着。

---

## 第一次设置（约 10 分钟，全部在浏览器里操作）

### 1. 注册并登录 GitHub
打开 https://github.com ，点 **Sign up** 注册（用邮箱就行），登录。

### 2. 新建仓库
- 右上角 **+** → **New repository**
- Repository name 填 `bili-stats`
- 选 **Public**（免费发布网站要求公开）
- 下面的选项都别勾 → 点 **Create repository**

### 3. 上传文件
- 在新仓库页面点蓝色小字 **uploading an existing file**
- 解压 `bili-stats-github.zip`，打开里面的 `bili-stats` 文件夹，**全选里面的所有内容**（包括 `.github` 文件夹）拖进网页
- 等上传完，点下方绿色 **Commit changes**

**检查一下**：仓库首页的文件列表里要有 `.github` 文件夹。
Mac 默认隐藏以点开头的文件夹，可能会漏传。没有的话：
- 点 **Add file → Create new file**
- 文件名一栏输入 `.github/workflows/collect.yml`（输入 `/` 会自动变成文件夹）
- 用记事本打开压缩包里的 `workflow-collect-backup.yml`，全部复制粘贴进去 → **Commit changes**

### 4. 允许自动保存数据
**Settings**（仓库顶部那一排）→ 左侧 **Actions** → **General** → 拉到最下面 **Workflow permissions**
→ 选 **Read and write permissions** → **Save**

### 5. 手动运行第一次抓取
- 点顶部 **Actions**
- 如果出现绿色按钮 "I understand my workflows, go ahead and enable them"，点它
- 左侧点 **抓取B站数据** → 右边 **Run workflow** → 再点绿色 **Run workflow**
- 等 1～3 分钟，出现绿色 ✓ 就成功了

### 6. 发布网站
**Settings** → 左侧 **Pages** → Build and deployment 下：
- Source 选 **Deploy from a branch**
- Branch 选 **main**，右边文件夹选 **/docs** → **Save**

等 1～2 分钟刷新这个页面，顶部会显示网址：
**`https://你的用户名.github.io/bili-stats/`** —— 这就是你的网站，可以收藏或发给别人。

之后每小时自动更新，什么都不用管。

---

## 可选：遇到 B 站风控时
如果网页右上角提示 `code=-352`、`-412` 之类的错误，说明 B 站拦截了请求（GitHub 的服务器在海外，偶尔会被拦）。可以填上你的 B 站 Cookie：

1. 电脑浏览器登录 bilibili.com → 按 F12 → 选 **Network（网络）** → 刷新页面 → 点任意一个 `api.bilibili.com` 开头的请求 → 在 Request Headers 里找到 `Cookie`，复制整段值
2. 仓库 **Settings → Secrets and variables → Actions → New repository secret**
3. Name 填 `BILI_COOKIE`，Secret 粘贴刚才的值 → **Add secret**

Secret 是加密保存的，别人看不到，**千万不要**把 Cookie 直接写进仓库文件里（仓库是公开的）。

## 修改设置
在仓库里点开 `config.json` → 右上角铅笔图标编辑 → **Commit changes**：
- `mid`：要统计的账号 UID
- `max_videos`：最多跟踪多少个视频（从最新往前），默认 150
- `detail_top_n`：最新多少个视频额外抓点赞/投币/收藏/分享，默认 30
- `dynamic_pages`：动态抓几页（每页约 12 条）

改抓取频率：编辑 `.github/workflows/collect.yml` 里的 `cron` 那一行
- 每小时：`"17 * * * *"`（默认）
- 每 2 小时：`"17 */2 * * *"`
- 每 6 小时：`"17 */6 * * *"`

## 注意
- GitHub 的定时任务高峰期可能推迟几分钟到半小时，属于正常现象。
- 数据都在 `docs/data/` 里（JSON 文件），14 天内保留每小时数据，更早的每天保留一个点。
- 网站是公开的，知道网址的人都能看到。
- 抓取失败不会丢失已有数据，网页右上角会显示错误原因。
