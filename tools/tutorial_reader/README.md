# 图文教程维护

正文维护在 `docs/tutorials/zh-CN`，真实结果在 `docs/tutorials/results`，图片在 `docs/tutorials/assets`。
HTML是这些文件的生成物，不单独编辑HTML里的方法、参数或数字。

## 构建

在本目录安装 `package.json` 的构建依赖，或设置环境变量 `RASP_DOC_NODE_MODULES` 指向已配置的依赖目录。
从仓库根目录执行：

```powershell
node tools/build_tutorial_reader.cjs
```

读者直接打开 `docs/tutorials/guide/index.html`；没有网络资源、CDN、后台服务或运行时npm依赖。
移动教程时保留仓库相对目录，避免丢失图片和输入文件链接。GitHub直接渲染Markdown，HTML供下载后阅读或静态托管。

## 检查

检查脚本需要Playwright及兼容的Chromium浏览器；`RASP_DOC_BROWSER` 可指定已安装浏览器的exe，不自动下载。
输出目录必须是全新的D盘目录；脚本设置临时目录到该位置。

```powershell
node tools/check_tutorial_reader.cjs --workdir D:/tutorial-reader-check
```

检查文件指纹、页面链接、每章配图、图片解码、桌面与窄屏溢出、目录筛选、图片放大/关闭和页内跳转。
截图和浏览器临时文件不复制进教程。生成器只复制Lucide图标的必要许可证，不复制工具运行环境。
