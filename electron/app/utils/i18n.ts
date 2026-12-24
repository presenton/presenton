import { app } from "electron";

/**
 * Minimal main-process localization for the Electron shell (native dialogs,
 * error boxes, the injected update banner and the application menu).
 *
 * The Next.js renderer has its own next-intl catalogs (servers/nextjs/messages);
 * this file only covers strings owned by the desktop main process. English is
 * the default so behaviour stays identical for non-Chinese systems.
 */
export type DesktopLocale = "en" | "zh";

const EN_MESSAGES = {
  "dialog.ok": "OK",
  "dialog.cancel": "Cancel",
  "dialog.downloaded.title": "File Downloaded",
  "dialog.downloaded.message": "What would you like to do?",
  "dialog.downloaded.openFile": "Open File",
  "dialog.downloaded.openFolder": "Open Folder",
  "dialog.openFailed.fileTitle": "Could Not Open File",
  "dialog.openFailed.folderTitle": "Could Not Open Folder",
  "dialog.openFailed.message":
    "The exported file was saved, but Presenton could not open the {target}.",
  "dialog.openFailed.detail": "{reason}\n\nSaved location:\n{path}",
  "dialog.openFailed.noApplication":
    "No application is registered to open this item.",
  "dialog.target.file": "file",
  "dialog.target.folder": "folder",
  "openTarget.unsupportedUrl": "Only http and https links can be opened.",
  "openTarget.openLinkFailed":
    "The operating system could not open this link.",
  "openTarget.invalidPath": "The file path is invalid.",
  "openTarget.missingPath": "The file or folder no longer exists.",
  "openTarget.openPathFailed":
    "The operating system could not open this file or folder.",
  "main.openLink.title": "Could Not Open Link",
  "main.openLink.message": "Presenton could not open this link in your browser.",
  "main.openLink.noApplication":
    "No application is registered to open this link.",
  "main.startupFailed.title": "Presenton Could Not Start",
  "main.startupFailed.message":
    "The local application servers failed to start.\n\n{detail}",
  "export.devRuntimeMissing":
    "The export runtime is missing. Run npm run setup:desktop-runtime in the electron directory, then restart the desktop development app.",
  "export.runtimeMissing":
    "The export browser is missing from this installation. Reinstall Presenton to restore export support.",
  "export.storeChromiumMissing":
    "Export could not prepare Chromium for this Microsoft Store install. Restart Presenton and try again.",
  "export.outputMissing": "Export finished but output file was not found.",
  "export.completed": "Export completed.",
  "export.failed": "Export failed.",
  "export.allRuntimesFailed":
    "Export failed to start with all runtimes.\n{failures}",
  "export.responseMissing":
    "Export task completed without creating a response file.",
  "update.available":
    "Presenton {version} is available — you have {current}",
  "update.download": "Download update",
  "update.viewDetails": "View details",
  "update.whatsNew": "What's new in {version}",
  "update.dismiss": "Dismiss",
  "menu.file": "File",
  "menu.edit": "Edit",
  "menu.view": "View",
  "menu.window": "Window",
  "menu.help": "Help",
  "menu.quit": "Quit",
  "menu.about": "About Presenton",
  "menu.services": "Services",
  "menu.hide": "Hide Presenton",
  "menu.hideOthers": "Hide Others",
  "menu.showAll": "Show All",
  "menu.undo": "Undo",
  "menu.redo": "Redo",
  "menu.cut": "Cut",
  "menu.copy": "Copy",
  "menu.paste": "Paste",
  "menu.delete": "Delete",
  "menu.selectAll": "Select All",
  "menu.reload": "Reload",
  "menu.forceReload": "Force Reload",
  "menu.toggleDevTools": "Toggle Developer Tools",
  "menu.resetZoom": "Actual Size",
  "menu.zoomIn": "Zoom In",
  "menu.zoomOut": "Zoom Out",
  "menu.toggleFullScreen": "Toggle Full Screen",
  "menu.minimize": "Minimize",
  "menu.zoom": "Zoom",
  "menu.close": "Close",
  "menu.learnMore": "Learn More",
  "menu.documentation": "Documentation",
  "menu.communityDiscussions": "Community Discussions",
  "menu.searchIssues": "Search Issues",
} as const;

export type DesktopMessageKey = keyof typeof EN_MESSAGES;

const ZH_MESSAGES: Record<DesktopMessageKey, string> = {
  "dialog.ok": "确定",
  "dialog.cancel": "取消",
  "dialog.downloaded.title": "文件已下载",
  "dialog.downloaded.message": "你想怎么处理？",
  "dialog.downloaded.openFile": "打开文件",
  "dialog.downloaded.openFolder": "打开文件夹",
  "dialog.openFailed.fileTitle": "无法打开文件",
  "dialog.openFailed.folderTitle": "无法打开文件夹",
  "dialog.openFailed.message": "导出的文件已保存，但 Presenton 无法打开该{target}。",
  "dialog.openFailed.detail": "{reason}\n\n保存位置：\n{path}",
  "dialog.openFailed.noApplication": "没有可用于打开此项目的应用程序。",
  "dialog.target.file": "文件",
  "dialog.target.folder": "文件夹",
  "openTarget.unsupportedUrl": "只能打开 http 和 https 链接。",
  "openTarget.openLinkFailed": "操作系统无法打开此链接。",
  "openTarget.invalidPath": "文件路径无效。",
  "openTarget.missingPath": "文件或文件夹已不存在。",
  "openTarget.openPathFailed": "操作系统无法打开此文件或文件夹。",
  "main.openLink.title": "无法打开链接",
  "main.openLink.message": "Presenton 无法在浏览器中打开此链接。",
  "main.openLink.noApplication": "没有可用于打开此链接的应用程序。",
  "main.startupFailed.title": "Presenton 无法启动",
  "main.startupFailed.message": "本地应用服务启动失败。\n\n{detail}",
  "export.devRuntimeMissing":
    "缺少导出运行时。请在 electron 目录中运行 npm run setup:desktop-runtime，然后重启桌面开发应用。",
  "export.runtimeMissing":
    "此安装缺少导出浏览器。请重新安装 Presenton 以恢复导出功能。",
  "export.storeChromiumMissing":
    "导出功能无法为此 Microsoft Store 安装准备 Chromium。请重启 Presenton 后重试。",
  "export.outputMissing": "导出已完成，但未找到输出文件。",
  "export.completed": "导出完成。",
  "export.failed": "导出失败。",
  "export.allRuntimesFailed": "所有运行时都无法启动导出。\n{failures}",
  "export.responseMissing": "导出任务已完成，但未生成响应文件。",
  "update.available": "Presenton {version} 已发布 —— 你当前使用的是 {current}",
  "update.download": "下载更新",
  "update.viewDetails": "查看详情",
  "update.whatsNew": "{version} 更新内容",
  "update.dismiss": "关闭",
  "menu.file": "文件",
  "menu.edit": "编辑",
  "menu.view": "视图",
  "menu.window": "窗口",
  "menu.help": "帮助",
  "menu.quit": "退出",
  "menu.about": "关于 Presenton",
  "menu.services": "服务",
  "menu.hide": "隐藏 Presenton",
  "menu.hideOthers": "隐藏其他",
  "menu.showAll": "全部显示",
  "menu.undo": "撤销",
  "menu.redo": "重做",
  "menu.cut": "剪切",
  "menu.copy": "复制",
  "menu.paste": "粘贴",
  "menu.delete": "删除",
  "menu.selectAll": "全选",
  "menu.reload": "重新加载",
  "menu.forceReload": "强制重新加载",
  "menu.toggleDevTools": "切换开发者工具",
  "menu.resetZoom": "实际大小",
  "menu.zoomIn": "放大",
  "menu.zoomOut": "缩小",
  "menu.toggleFullScreen": "切换全屏",
  "menu.minimize": "最小化",
  "menu.zoom": "缩放",
  "menu.close": "关闭",
  "menu.learnMore": "了解更多",
  "menu.documentation": "文档",
  "menu.communityDiscussions": "社区讨论",
  "menu.searchIssues": "搜索问题",
};

const MESSAGE_TABLES: Record<DesktopLocale, Record<DesktopMessageKey, string>> = {
  en: EN_MESSAGES,
  zh: ZH_MESSAGES,
};

function normalizeLocaleTag(tag: string | undefined): DesktopLocale | undefined {
  const raw = tag?.trim().toLowerCase();
  if (!raw) {
    return undefined;
  }
  const primary = raw.split(/[-_.]/)[0];
  if (primary === "zh") {
    return "zh";
  }
  if (primary === "en") {
    return "en";
  }
  return undefined;
}

let cachedLocale: DesktopLocale | undefined;

/**
 * Resolves the desktop locale from (in order) an explicit PRESENTON_LOCALE
 * override, the OS/Chromium locale, preferred system languages and the
 * environment variables used by Linux/macOS shells.
 */
export function resolveDesktopLocale(): DesktopLocale {
  if (cachedLocale) {
    return cachedLocale;
  }

  const explicit = normalizeLocaleTag(process.env.PRESENTON_LOCALE);
  if (explicit) {
    cachedLocale = explicit;
    return cachedLocale;
  }

  const candidates: Array<string | undefined> = [];
  try {
    if (app.isReady()) {
      candidates.push(app.getLocale());
    }
    if (typeof app.getPreferredSystemLanguages === "function") {
      candidates.push(...app.getPreferredSystemLanguages());
    }
  } catch {
    /* Locale lookups are best-effort. */
  }
  try {
    candidates.push(Intl.DateTimeFormat().resolvedOptions().locale);
  } catch {
    /* Intl may be unavailable in stripped runtimes. */
  }
  candidates.push(process.env.LC_ALL, process.env.LC_MESSAGES, process.env.LANG);

  for (const candidate of candidates) {
    const resolved = normalizeLocaleTag(candidate);
    if (resolved) {
      cachedLocale = resolved;
      return cachedLocale;
    }
  }

  // Chinese edition: the desktop shell falls back to Simplified Chinese when
  // the OS locale is neither Chinese nor English.
  cachedLocale = "zh";
  return cachedLocale;
}

export function desktopLocale(): DesktopLocale {
  return resolveDesktopLocale();
}

/** Translates a main-process message, replacing `{name}` placeholders. */
export function t(
  key: DesktopMessageKey,
  vars?: Record<string, string | number>,
): string {
  const table = MESSAGE_TABLES[resolveDesktopLocale()];
  const template = table[key] ?? EN_MESSAGES[key];
  if (!vars) {
    return template;
  }
  return template.replace(/\{(\w+)\}/g, (match, name: string) =>
    Object.prototype.hasOwnProperty.call(vars, name)
      ? String(vars[name])
      : match,
  );
}
