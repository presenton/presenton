import { dialog } from "electron";
import path from "path";
import { t } from "./i18n";
import { openLocalPath, showOpenTargetErrorDialog } from "./open-target";
import { safeError } from "./safe-console";

export async function showFileDownloadedDialog(filePath: string): Promise<boolean> {
  try {
    const { response } = await dialog.showMessageBox({
      type: "question",
      buttons: [
        t("dialog.downloaded.openFile"),
        t("dialog.downloaded.openFolder"),
        t("dialog.cancel"),
      ],
      defaultId: 0,
      title: t("dialog.downloaded.title"),
      message: t("dialog.downloaded.message"),
    });

    let targetPath: string | undefined;
    let targetLabel: "file" | "folder" | undefined;

    if (response === 0) {
      targetPath = filePath;
      targetLabel = "file";
    } else if (response === 1) {
      targetPath = path.dirname(filePath);
      targetLabel = "folder";
    }

    if (targetPath && targetLabel) {
      const result = await openLocalPath(targetPath);
      if (!result.success) {
        const targetName = t(
          targetLabel === "file" ? "dialog.target.file" : "dialog.target.folder",
        );
        await showOpenTargetErrorDialog({
          title: t(
            targetLabel === "file"
              ? "dialog.openFailed.fileTitle"
              : "dialog.openFailed.folderTitle",
          ),
          message: t("dialog.openFailed.message", { target: targetName }),
          detail: t("dialog.openFailed.detail", {
            reason: result.message || t("dialog.openFailed.noApplication"),
            path: filePath,
          }),
        });
      }
    }

    return true;
  } catch (error) {
    safeError("Error handling downloaded file:", error);
    return false;
  }
}
