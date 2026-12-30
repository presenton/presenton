"use client";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { ChevronRight, CirclePlus, Upload } from "lucide-react";
import { toast } from "sonner";
import CreateCustomTemplate from "./CreateCustomTemplate";
import TemplateService from "../../../services/api/template";
import Link from "next/link";
import { trackEvent, MixpanelEvent } from "@/utils/mixpanel";
import { ensureTailwindBrowserScript } from "@/lib/tailwind-browser";
import { useTemplateSummaries, TemplateTab } from "../../../hooks/useTemplateSummaries";
import {
  ProcessingTemplateListCard,
  TemplateListLoadingState,
  TemplateListEmptyState,
} from "../../../components/TemplateListUi";
import {
  compareTemplateLibraryItems,
  TemplateLibraryCard,
  TemplateLibraryControls,
  type TemplateLibrarySort,
} from "./TemplateLibraryUi";

const LayoutPreview = () => {
  const t = useTranslations("templates");
  const [tab, setTab] = useState<TemplateTab>("default");
  const router = useRouter();
  const importRef = useRef<HTMLInputElement>(null);
  const [importing, setImporting] = useState(false);
  const {
    defaultTemplates,
    customTemplates,
    processingTemplateTasks,
    retryTemplateTask,
    loading,
    error,
  } = useTemplateSummaries({ includeProcessingTemplateTasks: true });
  const [retryingTaskId, setRetryingTaskId] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<TemplateLibrarySort>("name-asc");

  useEffect(() => {
    const requestedTab = new URLSearchParams(window.location.search).get("tab");
    if (requestedTab === "custom" || requestedTab === "default") {
      setTab(requestedTab);
    }

    trackEvent(MixpanelEvent.Templates_Page_Viewed);
    ensureTailwindBrowserScript();
  }, []);

  const handleOpenTemplate = useCallback(
    (templateId: string, templateName: string, isDefault: boolean) => {
      trackEvent(
        isDefault
          ? MixpanelEvent.Templates_Inbuilt_Opened
          : MixpanelEvent.Templates_Custom_Opened,
        {
          template_id: templateId,
          template_name: templateName,
        }
      );
      router.push(`/template-preview?templateV2Id=${templateId}`);
    },
    [router]
  );

  const handleTabChange = useCallback((nextTab: TemplateTab) => {
    trackEvent(MixpanelEvent.Templates_Tab_Switched, { tab: nextTab });
    setTab(nextTab);
  }, []);

  const handleRetryTemplate = useCallback(
    async (taskId: string) => {
      setRetryingTaskId(taskId);
      try {
        await retryTemplateTask(taskId);
        toast.success(t("processing.restarted"));
      } catch (error) {
        toast.error(t("processing.retryErrorTitle"), {
          description:
            error instanceof Error ? error.message : t("processing.retryErrorBody"),
        });
      } finally {
        setRetryingTaskId(null);
      }
    },
    [retryTemplateTask, t]
  );

  const handleImport = async (file: File) => {
    setImporting(true);
    try {
      const id = await TemplateService.importTemplate(file);
      toast.success(t("portable.imported"));
      router.push(`/template-preview?templateV2Id=${encodeURIComponent(id)}`);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t("portable.importFailed"));
    } finally {
      setImporting(false);
    }
  };

  const handleExport = async (id: string, name: string) => {
    try {
      const blob = await TemplateService.exportTemplate(id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${name.replace(/[\\/:*?"<>|]/g, "_") || "template"}.presenton.json`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t("portable.exportFailed"));
    }
  };

  const activeTemplates = tab === "default" ? defaultTemplates : customTemplates;
  const normalizedQuery = query.trim().toLowerCase();
  const visibleTemplates = useMemo(
    () => activeTemplates
      .filter((template) => [template.name, template.description]
        .some((value) => value?.toLowerCase().includes(normalizedQuery)))
      .sort((left, right) => compareTemplateLibraryItems(left, right, sort)),
    [activeTemplates, normalizedQuery, sort],
  );
  const visibleTasks = useMemo(
    () => processingTemplateTasks
      .filter((task) => [task.data?.name || "New template", task.message]
        .some((value) => value?.toLowerCase().includes(normalizedQuery)))
      .sort((left, right) => compareTemplateLibraryItems(
        { name: left.data?.name, created_at: left.created_at },
        { name: right.data?.name, created_at: right.created_at },
        sort,
      )),
    [processingTemplateTasks, normalizedQuery, sort],
  );

  return (
    <div className="relative min-h-screen min-w-0 font-syne">
      <div className="sticky top-0 end-0 z-50 py-[28px] px-6 backdrop-blur">
        <div className="flex xl:flex-row flex-col gap-6 xl:gap-0 items-center justify-between">
          <h3 className="text-[28px] tracking-[-0.84px] font-syne font-normal text-[#101828] flex items-center gap-2">
            {t("heading")}
          </h3>
          <div className="flex gap-2.5 max-sm:w-full max-md:justify-center max-sm:flex-wrap">
            <input ref={importRef} type="file" accept=".json,application/json" className="hidden"
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (file) void handleImport(file);
              }} />
            <button type="button" disabled={importing} onClick={() => importRef.current?.click()}
              className="inline-flex items-center gap-2 rounded-xl border px-4 py-2.5 text-sm font-semibold disabled:opacity-50">
              <Upload aria-hidden="true" className="h-4 w-4" />{t("portable.import")}
            </button>
            <Link
              href="/custom-template"
              onClick={() => trackEvent(MixpanelEvent.Templates_New_Template_Clicked)}
              className="motion-press group inline-flex items-center font-syne font-semibold gap-2 rounded-xl px-4 py-2.5 text-black text-sm shadow-sm hover:shadow-md"
              aria-label={t("createAria")}
              style={{
                borderRadius: "48px",
                background:
                  "linear-gradient(270deg, #D5CAFC 2.4%, #E3D2EB 27.88%, #F4DCD3 69.23%, #FDE4C2 100%)",
              }}
            >
              <span className="hidden md:inline">{t("newTemplate")}</span>
              <span className="md:hidden">{t("new")}</span>
              <ChevronRight className="motion-arrow w-4 h-4 rtl:rotate-180" />
            </Link>
          </div>
        </div>
      </div>

      <section aria-label={t("libraryAria")} className="motion-fade mx-auto flex min-w-0 flex-col gap-5 px-4 pb-8 pt-[19px] sm:ps-6 sm:pe-2">
        <p className="flex min-h-[26px] flex-wrap items-center gap-1.5 text-base font-medium text-[#191919]">
          <span>{t("choosePrefix")}</span>
          <Link href="/custom-template" onClick={() => trackEvent(MixpanelEvent.Templates_New_Template_Clicked)} className="inline-flex items-center gap-1.5 rounded outline-none hover:underline focus-visible:ring-2 focus-visible:ring-[#7A5AF8]/30">
            <CirclePlus aria-hidden="true" className="h-4 w-4 text-[#7A5AF8]" strokeWidth={1.67} />{t("createOwn")}
          </Link>
        </p>
        <TemplateLibraryControls tab={tab} onTabChange={handleTabChange} query={query} onQueryChange={setQuery} sort={sort} onSortChange={setSort} />

        <div aria-live="polite" aria-busy={loading}>
          {loading ? (
            <TemplateListLoadingState />
          ) : error ? (
            <TemplateListEmptyState message={t("empty.loadError", { error })} />
          ) : tab === "custom" ? (
            <>
              <div className="grid grid-cols-1 items-stretch gap-5 md:grid-cols-2 xl:grid-cols-4">
                <CreateCustomTemplate libraryPage />
                {visibleTasks.map((task) => (
                  <ProcessingTemplateListCard
                    key={task.id}
                    task={task}
                    retrying={retryingTaskId === task.id}
                    onRetry={() => void handleRetryTemplate(task.id)}
                  />
                ))}
                {visibleTemplates.map((template) => (
                  <TemplateLibraryCard
                    key={template.id}
                    template={template}
                    onOpen={() => handleOpenTemplate(template.id, template.name, false)}
                    onExport={() => void handleExport(template.id, template.name)}
                  />
                ))}
              </div>
              {normalizedQuery && visibleTemplates.length === 0 && visibleTasks.length === 0 && <TemplateListEmptyState message={t("empty.noMatch")} />}
            </>
          ) : visibleTemplates.length === 0 ? (
            <TemplateListEmptyState message={normalizedQuery ? t("empty.noMatch") : t("empty.noBuiltIn")} />
          ) : (
            <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-4">
              {visibleTemplates.map((template) => (
                <TemplateLibraryCard
                  key={template.id}
                  template={template}
                  onOpen={() => handleOpenTemplate(template.id, template.name, true)}
                />
              ))}
            </div>
          )}
        </div>
      </section>
    </div>
  );
};

export default LayoutPreview;
