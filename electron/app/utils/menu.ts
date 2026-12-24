import { app, Menu, shell, type MenuItemConstructorOptions } from "electron";
import { desktopLocale, t } from "./i18n";
import { safeWarn } from "./safe-console";

const LEARN_MORE_URL = "https://presenton.ai";
const DOCUMENTATION_URL = "https://docs.presenton.ai";
const COMMUNITY_URL = "https://discord.gg/9ZsKKxudNE";
const ISSUES_URL = "https://github.com/presenton/presenton/issues";

function openExternal(url: string): () => void {
  return () => {
    void shell.openExternal(url).catch((error) => {
      safeWarn(`[Presenton] Failed to open ${url}:`, error);
    });
  };
}

function buildMenuTemplate(isMac: boolean): MenuItemConstructorOptions[] {
  const template: MenuItemConstructorOptions[] = [];

  if (isMac) {
    template.push({
      label: app.name,
      submenu: [
        { role: "about", label: t("menu.about") },
        { type: "separator" },
        { role: "services", label: t("menu.services") },
        { type: "separator" },
        { role: "hide", label: t("menu.hide") },
        { role: "hideOthers", label: t("menu.hideOthers") },
        { role: "unhide", label: t("menu.showAll") },
        { type: "separator" },
        { role: "quit", label: t("menu.quit") },
      ],
    });
  } else {
    template.push({
      label: t("menu.file"),
      submenu: [{ role: "quit", label: t("menu.quit") }],
    });
  }

  template.push(
    {
      label: t("menu.edit"),
      submenu: [
        { role: "undo", label: t("menu.undo") },
        { role: "redo", label: t("menu.redo") },
        { type: "separator" },
        { role: "cut", label: t("menu.cut") },
        { role: "copy", label: t("menu.copy") },
        { role: "paste", label: t("menu.paste") },
        { role: "delete", label: t("menu.delete") },
        { type: "separator" },
        { role: "selectAll", label: t("menu.selectAll") },
      ],
    },
    {
      label: t("menu.view"),
      submenu: [
        { role: "reload", label: t("menu.reload") },
        { role: "forceReload", label: t("menu.forceReload") },
        { role: "toggleDevTools", label: t("menu.toggleDevTools") },
        { type: "separator" },
        { role: "resetZoom", label: t("menu.resetZoom") },
        { role: "zoomIn", label: t("menu.zoomIn") },
        { role: "zoomOut", label: t("menu.zoomOut") },
        { type: "separator" },
        { role: "togglefullscreen", label: t("menu.toggleFullScreen") },
      ],
    },
    {
      label: t("menu.window"),
      submenu: [
        { role: "minimize", label: t("menu.minimize") },
        ...(isMac
          ? ([{ role: "zoom", label: t("menu.zoom") }, { role: "front" }] as MenuItemConstructorOptions[])
          : ([{ role: "close", label: t("menu.close") }] as MenuItemConstructorOptions[])),
      ],
    },
    {
      label: t("menu.help"),
      role: "help",
      submenu: [
        { label: t("menu.learnMore"), click: openExternal(LEARN_MORE_URL) },
        { label: t("menu.documentation"), click: openExternal(DOCUMENTATION_URL) },
        {
          label: t("menu.communityDiscussions"),
          click: openExternal(COMMUNITY_URL),
        },
        { label: t("menu.searchIssues"), click: openExternal(ISSUES_URL) },
      ],
    },
  );

  return template;
}

/**
 * Installs a localized application menu on Chinese systems. English (and any
 * other locale) keeps Electron's built-in default menu untouched.
 */
export function installLocalizedApplicationMenu(): void {
  if (desktopLocale() !== "zh") {
    return;
  }

  try {
    const isMac = process.platform === "darwin";
    Menu.setApplicationMenu(Menu.buildFromTemplate(buildMenuTemplate(isMac)));
  } catch (error) {
    safeWarn("[Presenton] Failed to install localized application menu:", error);
  }
}
