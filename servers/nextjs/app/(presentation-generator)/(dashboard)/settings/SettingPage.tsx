"use client";
import React, { useState, useEffect, useCallback } from "react";
import { Loader2, ChevronRight } from "lucide-react";
import { notify } from "@/components/ui/sonner";
import { RootState } from "@/store/store";
import { useSelector } from "react-redux";
import {
  getLLMConfigValidationError,
  handleSaveLLMConfig,
} from "@/utils/storeHelpers";
import { isOllamaModelAvailable } from "@/utils/providerUtils";
import { providerSetupNavigationAction } from "@/lib/provider-setup-navigation";
import { useRouter, usePathname } from "next/navigation";
import { useTranslations } from "next-intl";
import { LLMConfig } from "@/types/llm_config";
import { trackEvent, MixpanelEvent } from "@/utils/mixpanel";
import SettingSideBar, { SettingsSection } from "./SettingSideBar";
import TextProvider from "./TextProvider";
import ImageProvider from "./ImageProvider";
import WebSearchProvider from "./WebSearchProvider";
import PrivacySettings from "./PrivacySettings";
import PreferencesSettings from "./PreferencesSettings";
import {
  IMAGE_PROVIDERS,
  LLM_PROVIDERS,
  WEB_SEARCH_PROVIDERS,
} from "@/utils/providerConstants";
import { ImagesApi } from "@/app/(presentation-generator)/services/api/images";
import { getApiUrl } from "@/utils/api";
import LogoutButton from "@/components/Auth/LogoutButton";
import AdminPanel from "../admin/AdminPanel";
import {
  CHATGPT_AUTH_REQUIRED_EVENT,
  requestChatGptReauth,
} from "@/utils/chatgptAuth";

const STOCK_IMAGE_PROVIDERS = new Set(["pexels", "pixabay"]);

// Button state interface
interface ButtonState {
  isLoading: boolean;
  isDisabled: boolean;
  showProgress: boolean;
  progressPercentage?: number;
  status?: string;
}

const SettingsPage = ({ authDisabled = false }: { authDisabled?: boolean }) => {
  const t = useTranslations("settings");
  const router = useRouter();
  const pathname = usePathname();
  const [selectedProvider, setSelectedProvider] = useState<SettingsSection>("text-provider");
  const userConfigState = useSelector((state: RootState) => state.userConfig);
  const [llmConfig, setLlmConfig] = useState<LLMConfig>(
    userConfigState.llm_config
  );
  const isAdmin = userConfigState.role === "admin";
  const [buttonState, setButtonState] = useState<ButtonState>({
    isLoading: false,
    isDisabled: false,
    showProgress: false,
  });

  const handleTextProviderInputChange = useCallback(
    (value: string | boolean | number | string[], field: string) => {
      setLlmConfig((prev) => ({
        ...prev,
        [field]: value,
      }));
    },
    []
  );

  useEffect(() => {
    setLlmConfig(userConfigState.llm_config);
  }, [userConfigState.llm_config]);

  useEffect(() => {
    const handleChatGptReauth = () => {
      setSelectedProvider("text-provider");
    };

    window.addEventListener(CHATGPT_AUTH_REQUIRED_EVENT, handleChatGptReauth);
    return () => {
      window.removeEventListener(CHATGPT_AUTH_REQUIRED_EVENT, handleChatGptReauth);
    };
  }, []);

  const selectSettingsSection = (section: SettingsSection) => {
    trackEvent(MixpanelEvent.Settings_Tab_Switched, {
      from_section: selectedProvider,
      to_section: section,
    });
    setSelectedProvider(section);
  };

  useEffect(() => {
    trackEvent(MixpanelEvent.Settings_Section_Entered, {
      section: selectedProvider,
      image_generation_enabled: !llmConfig.DISABLE_IMAGE_GENERATION,
      web_search_enabled: !!llmConfig.WEB_GROUNDING,
    });
  }, [selectedProvider, llmConfig.DISABLE_IMAGE_GENERATION, llmConfig.WEB_GROUNDING]);

  const ensureSelectedStockProviderReady = async (): Promise<boolean> => {
    if (llmConfig.LLM === "presenton" || llmConfig.DISABLE_IMAGE_GENERATION) {
      return true;
    }

    const provider = (llmConfig.IMAGE_PROVIDER || "").toLowerCase();
    if (!STOCK_IMAGE_PROVIDERS.has(provider)) {
      return true;
    }

    const providerApiKey =
      provider === "pexels" ? llmConfig.PEXELS_API_KEY : llmConfig.PIXABAY_API_KEY;

    try {
      await ImagesApi.searchStockImages("business", 1, {
        provider,
        apiKey: providerApiKey,
        strictApiKey: true,
      });
      return true;
    } catch (error: any) {
      notify.error(
        "Cannot save settings",
        error?.message ||
        `Unable to reach ${provider} with the provided API key. Please verify your settings and try again.`
      );
      return false;
    }
  };


  const checkCurrentAuthStatus = async () => {
    try {
      const res = await fetch(getApiUrl("/api/v1/ppt/codex/auth/status"));
      if (!res.ok) {
        return false;
      }
      const data = await res.json();
      if (data.status === "authenticated") {
        return true;
      } else {
        return false;
      }
    } catch {
      return false;
    }
  };
  const checkPresentonAuthStatus = async () => {
    try {
      const response = await fetch(
        getApiUrl("/api/v1/auth/presenton/status"),
        {
          credentials: "include",
          cache: "no-store",
        }
      );
      if (!response.ok) return false;
      const data = (await response.json()) as { linked?: boolean };
      return data.linked === true;
    } catch {
      return false;
    }
  };
  const handleSaveConfig = async () => {

    if (llmConfig.LLM === 'codex') {
      const isAuthenticated = await checkCurrentAuthStatus();
      if (!isAuthenticated) {
        requestChatGptReauth({
          message: "Please sign in to ChatGPT again from Settings.",
          source: "settings-save",
        });
        return;
      }
    }
    if (llmConfig.LLM === "presenton") {
      const isConnected = await checkPresentonAuthStatus();
      if (!isConnected) {
        notify.warning(
          "Connect Presenton first",
          "Sign in to Presenton Cloud before selecting it as the text provider."
        );
        setSelectedProvider("text-provider");
        return;
      }
    }
    trackEvent(MixpanelEvent.Settings_SaveConfiguration_Button_Clicked, {
      pathname,
    });
    const validationError = getLLMConfigValidationError(llmConfig);
    if (validationError) {
      notify.warning("Cannot save settings", validationError);
      if (
        selectedProvider === "image-provider" &&
        ((llmConfig.LLM === "openai" && !String(llmConfig.OPENAI_MODEL || "").trim()) ||
          (llmConfig.LLM === "deepseek" && !String(llmConfig.DEEPSEEK_MODEL || "").trim()))
      ) {
        setSelectedProvider("text-provider");
      }
      return;
    }

    const providerReady = await ensureSelectedStockProviderReady();
    if (!providerReady) {
      return;
    }

    try {
      setButtonState((prev) => ({
        ...prev,
        isLoading: true,
        isDisabled: true,
      }));
      trackEvent(MixpanelEvent.Settings_SaveConfiguration_API_Call);
      if (
        llmConfig.LLM === "ollama" &&
        llmConfig.OLLAMA_MODEL &&
        !(await isOllamaModelAvailable(
          llmConfig.OLLAMA_MODEL,
          llmConfig.OLLAMA_URL
        ))
      ) {
        throw new Error(
          `The selected model "${llmConfig.OLLAMA_MODEL}" is not available at ${llmConfig.OLLAMA_URL}. Check models and select an available model.`
        );
      }
      await handleSaveLLMConfig(llmConfig);
      notify.success(t("savedTitle"), t("savedBody"));
      setButtonState((prev) => ({
        ...prev,
        isLoading: false,
        isDisabled: false,
      }));
    } catch (error) {
      const message =
        error instanceof Error ? error.message : t("errorBody");
      notify.error(t("errorTitle"), message);
      setButtonState((prev) => ({
        ...prev,
        isLoading: false,
        isDisabled: false,
      }));
    }
  };

  useEffect(() => {
    if (!isAdmin) {
      router.push("/dashboard");
    }
  }, [isAdmin, router]);

  if (!isAdmin) {
    return null;
  }

  const textProviderKey = llmConfig.LLM || "";
  const textProviderLabel =
    LLM_PROVIDERS[textProviderKey]?.label || textProviderKey || "No text provider";
  const selectedTextModel =
    textProviderKey === "presenton"
      ? ""
      : textProviderKey === "openai"
      ? llmConfig.OPENAI_MODEL
      : textProviderKey === "deepseek"
        ? llmConfig.DEEPSEEK_MODEL
      : textProviderKey === "google"
        ? llmConfig.GOOGLE_MODEL
        : textProviderKey === "vertex"
          ? llmConfig.VERTEX_MODEL
          : textProviderKey === "azure"
            ? llmConfig.AZURE_OPENAI_MODEL
          : textProviderKey === "bedrock"
            ? llmConfig.BEDROCK_MODEL
            : textProviderKey === "openrouter"
              ? llmConfig.OPENROUTER_MODEL
              : textProviderKey === "fireworks"
                ? llmConfig.FIREWORKS_MODEL
                : textProviderKey === "together"
                  ? llmConfig.TOGETHER_MODEL
              : textProviderKey === "cerebras"
                ? llmConfig.CEREBRAS_MODEL
                : textProviderKey === "litellm"
                    ? llmConfig.LITELLM_MODEL
                    : textProviderKey === "lmstudio"
                      ? llmConfig.LMSTUDIO_MODEL
                    : textProviderKey === "anthropic"
                      ? llmConfig.ANTHROPIC_MODEL
                      : textProviderKey === "ollama"
                        ? llmConfig.OLLAMA_MODEL
                        : textProviderKey === "custom"
                          ? llmConfig.CUSTOM_MODEL
                          : textProviderKey === "codex"
                            ? llmConfig.CODEX_MODEL
                            : "";
  const textSummary = selectedTextModel
    ? `${textProviderLabel} (${selectedTextModel})`
    : textProviderLabel;

  const imageSummary = textProviderKey === "presenton"
    ? t("summary.cloudImages")
    : llmConfig.DISABLE_IMAGE_GENERATION
      ? t("summary.imageDisabled")
      : llmConfig.IMAGE_PROVIDER
        ? IMAGE_PROVIDERS[llmConfig.IMAGE_PROVIDER]?.label ||
        llmConfig.IMAGE_PROVIDER
        : t("summary.noImageProvider");
  const webSearchProviderKey = (llmConfig.WEB_SEARCH_PROVIDER || "").toLowerCase();
  const webSearchSummary = textProviderKey === "presenton"
    ? t("summary.cloudWebSearch")
    : llmConfig.WEB_GROUNDING
      ? t("summary.web", { provider: WEB_SEARCH_PROVIDERS[webSearchProviderKey]?.label || t("summary.noProvider") })
      : t("summary.webDisabled");

  useEffect(() => {
    if (
      llmConfig.LLM === "presenton" &&
      (selectedProvider === "image-provider" || selectedProvider === "web-search-provider")
    ) {
      setSelectedProvider("text-provider");
    }
  }, [llmConfig.LLM, selectedProvider]);


  useEffect(() => {

    if (
      !llmConfig.LLM ||
      (llmConfig.LLM === "codex" && !llmConfig.CODEX_MODEL) ||
      (llmConfig.LLM === "openai" && !llmConfig.OPENAI_MODEL) ||
      (llmConfig.LLM === "deepseek" && !llmConfig.DEEPSEEK_MODEL) ||
      (llmConfig.LLM === "google" && !llmConfig.GOOGLE_MODEL) ||
      (llmConfig.LLM === "vertex" && !llmConfig.VERTEX_MODEL) ||
      (llmConfig.LLM === "azure" && !llmConfig.AZURE_OPENAI_MODEL) ||
      (llmConfig.LLM === "bedrock" && !llmConfig.BEDROCK_MODEL) ||
      (llmConfig.LLM === "openrouter" && !llmConfig.OPENROUTER_MODEL) ||
      (llmConfig.LLM === "fireworks" && !llmConfig.FIREWORKS_MODEL) ||
      (llmConfig.LLM === "together" && !llmConfig.TOGETHER_MODEL) ||
      (llmConfig.LLM === "cerebras" && !llmConfig.CEREBRAS_MODEL) ||
      (llmConfig.LLM === "litellm" && !llmConfig.LITELLM_MODEL) ||
      (llmConfig.LLM === "lmstudio" && !llmConfig.LMSTUDIO_MODEL) ||
      (llmConfig.LLM === "anthropic" && !llmConfig.ANTHROPIC_MODEL) ||
      (llmConfig.LLM === "ollama" &&
        (!llmConfig.OLLAMA_URL?.trim() || !llmConfig.OLLAMA_MODEL)) ||
      (llmConfig.LLM === "custom" && !llmConfig.CUSTOM_MODEL)
    ) {
      const currentUrl = window.location.href;

      const handleBeforeUnload = (e: BeforeUnloadEvent) => {
        console.log("beforeunload");
        e.preventDefault();
        e.returnValue = "";
      };

      const handleClick = (e: MouseEvent) => {


        const target = e.target as HTMLElement | null;
        const link = target?.closest("a");

        if (!link) return;

        const href = link.getAttribute("href");
        const targetAttr = link.getAttribute("target");

        const action = providerSetupNavigationAction(href, targetAttr, window.location.href);
        if (action === "block") {
          e.preventDefault();
          return;
        }
        if (action === "warn") {

          notify.warning(
            "Provider setup required",
            !llmConfig.LLM
              ? "Choose and configure a text provider before opening other pages."
              : "Complete the selected text provider configuration and save it before leaving Settings.",
            { id: "provider-setup-required" }
          );
          e.preventDefault();
          window.history.pushState(null, "", pathname);
        }
      };

      const handlePopState = () => {
        console.log("popstate");
        window.history.pushState(null, "", pathname);
      };

      window.addEventListener("beforeunload", handleBeforeUnload);
      window.addEventListener("popstate", handlePopState);
      document.addEventListener("click", handleClick, true);

      // keep current page in history
      window.history.pushState(null, "", currentUrl);

      return () => {
        window.removeEventListener("beforeunload", handleBeforeUnload);
        window.removeEventListener("popstate", handlePopState);
        document.removeEventListener("click", handleClick, true);
      };
    }

  }, [llmConfig, pathname]);



  return (
    <div className="relative flex h-screen flex-col overflow-hidden font-syne">
      <main className="mx-auto flex min-h-0 w-full flex-1 gap-6 overflow-hidden">
        <SettingSideBar
          className={selectedProvider === "admin" ? "max-md:hidden" : ""}
          selectedProvider={selectedProvider}
          setSelectedProvider={selectSettingsSection}
          presentonSelected={llmConfig.LLM === "presenton"}
          showAccountSections={!authDisabled}
        />
        {/* The save button sits in a footer row below the scrolling content, so it
            never covers the settings cards. */}
        <div className="flex min-h-0 min-w-0 w-full flex-1 flex-col">
        <div className={`custom_scrollbar min-h-0 min-w-0 w-full flex-1 overflow-y-auto pb-8 pe-5 ${selectedProvider === "admin" ? "max-md:ps-4 max-md:pe-4" : ""}`}>
          {selectedProvider !== "admin" && <div className="sticky end-0 top-0 z-40 mb-4 bg-white/90 py-[28px] backdrop-blur">
            <div className="flex  gap-3 items-center ">
              <h3 className=" text-[28px] tracking-[-0.84px] font-syne font-normal text-black flex items-center gap-2">
                {t("heading")}
              </h3>
              <p className="text-[10px] px-2.5 py-0.5 rounded-[50px] text-[#7A5AF8] border border-[#EDEEEF]  font-medium ">
                {textSummary} · {imageSummary} · {webSearchSummary}
              </p>
            </div>
          </div>}

          {!llmConfig.LLM && selectedProvider === "text-provider" && (
            <div
              role="alert"
              className="mb-5 me-7 rounded-[12px] border border-amber-200 bg-amber-50 px-5 py-4 text-[#713F12]"
            >
              <p className="text-sm font-semibold">{t("providerRequired.title")}</p>
              <p className="mt-1 text-xs leading-5">
                {t("providerRequired.body")}
              </p>
            </div>
          )}

          {selectedProvider === 'text-provider' && (
            <div className="motion-fade">
              <TextProvider
                onInputChange={handleTextProviderInputChange}
                llmConfig={llmConfig}
              />
            </div>
          )}
          {selectedProvider === 'image-provider' && llmConfig.LLM !== "presenton" && (
            <div className="motion-fade">
              <ImageProvider llmConfig={llmConfig} setLlmConfig={setLlmConfig} />
            </div>
          )}
          {selectedProvider === 'web-search-provider' && llmConfig.LLM !== "presenton" && (
            <div className="motion-fade">
              <WebSearchProvider llmConfig={llmConfig} setLlmConfig={setLlmConfig} />
            </div>
          )}
          {selectedProvider === 'privacy' && <div className="motion-fade"><PrivacySettings /></div>}
          {selectedProvider === 'preferences' && <div className="motion-fade"><PreferencesSettings /></div>}
          {selectedProvider === "admin" && !authDisabled && <div className="pt-7"><AdminPanel embedded onBackToSettings={() => selectSettingsSection("text-provider")} /></div>}
          {selectedProvider === "session" && !authDisabled && (
            <div className="motion-fade w-full max-w-lg space-y-5 rounded-[20px] border border-[#EDEEEF] bg-white p-7">
              <div>
                <h4 className="font-syne text-lg font-normal text-black">{t("signOutHeading")}</h4>
                <p className="mt-2 font-syne text-sm leading-relaxed text-[#494A4D]">
                  {t("session.body")}
                </p>
              </div>
              <LogoutButton
                label={t("signOut")}
                className="inline-flex w-full items-center justify-center gap-2 rounded-[58px] border border-[#EDEEEF] bg-[#7C51F8] px-5 py-3 font-syne text-xs font-semibold text-white transition hover:bg-[#6d46e6] disabled:cursor-not-allowed disabled:opacity-60"
              />
            </div>
          )}

        </div>

        {/* Save button — hidden on Sign out and Admin; nothing to save there */}
        {!["session", "admin"].includes(selectedProvider) ? (
          <div className="flex shrink-0 justify-end py-5 pe-5">
            <button
              onClick={handleSaveConfig}
              disabled={buttonState.isDisabled}
              style={{
                background:
                  "linear-gradient(270deg, #D5CAFC 2.4%, #E3D2EB 27.88%, #F4DCD3 69.23%, #FDE4C2 100%)",
                color: "#101323",
              }}
              className={`motion-press group font-syne font-semibold flex items-center justify-center gap-2 py-3 px-5 rounded-[58px] ${buttonState.isDisabled
                ? "bg-gray-400 cursor-not-allowed"
                : "bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 focus:ring-4 focus:ring-blue-200"
                } text-white`}
            >
              {buttonState.isLoading ? (
                <div className="flex items-center justify-center gap-2">
                  <Loader2 className="w-4 h-4 animate-spin" />
                  {t("saving")}
                </div>
              ) : (
                t("save")
              )}
              <ChevronRight className="motion-arrow w-4 h-4 rtl:rotate-180" />
            </button>
          </div>
        ) : null}
        </div>
      </main>

    </div>
  );
};

export default SettingsPage;
