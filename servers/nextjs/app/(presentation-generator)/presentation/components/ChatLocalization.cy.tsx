// Exercises chat loading, empty history and preset prompts in the supported interface
// languages against an in-memory chat adapter.
import { NextIntlClientProvider } from "next-intl";
import { Provider } from "react-redux";
import { AppDirectionProvider } from "@/components/AppDirectionProvider";
import { getLocaleDir } from "@/i18n/config";
import arabicMessages from "@/messages/ar.json";
import germanMessages from "@/messages/de.json";
import englishMessages from "@/messages/en.json";
import chineseMessages from "@/messages/zh.json";
import { store } from "@/store/store";
import Chat, { type ChatApiAdapter } from "./Chat";
import { TemplatePreviewLoadingState } from "../../template-preview/components/editor/TemplatePreviewStates";

const locales = [
  { locale: "en", messages: englishMessages },
  { locale: "zh", messages: chineseMessages },
  { locale: "de", messages: germanMessages },
  { locale: "ar", messages: arabicMessages },
] as const;

describe("chat and loading localization", () => {
  afterEach(() => {
    cy.document().then((document) => document.documentElement.removeAttribute("dir"));
  });

  for (const { locale, messages } of locales) {
    it(`renders chat states and inserts a localized preset in ${locale}`, () => {
      const dir = getLocaleDir(locale);
      let finishLoading: () => void = () => {};
      const adapter: ChatApiAdapter = {
        listConversations: () => new Promise((resolve) => {
          finishLoading = () => resolve([]);
        }),
        getHistory: async () => ({ messages: [] }),
        deleteConversation: async () => {},
        streamMessage: async () => {
          throw new Error("Choosing a preset should only fill the composer");
        },
      };

      cy.document().then((document) => {
        document.documentElement.dir = dir;
      });
      cy.mount(
        <NextIntlClientProvider locale={locale} messages={messages}>
          <AppDirectionProvider dir={dir}>
            <Provider store={store}>
              <Chat presentationId={`locale-fixture-${locale}`} chatAdapter={adapter} />
            </Provider>
          </AppDirectionProvider>
        </NextIntlClientProvider>,
      );

      cy.contains('[role="status"]', messages.chat.loading).should("be.visible");
      cy.then(() => finishLoading());
      cy.contains("h3", messages.chat.emptyDeck.replaceAll("\n", " ")).should("be.visible");
      cy.contains("button", messages.chat.history.newChat).should("be.visible");
      cy.get(`button[aria-label="${messages.chat.history.open}"]`).click();
      cy.contains(messages.chat.history.empty).should("be.visible");
      cy.contains(messages.chat.history.emptyHint).should("be.visible");
      cy.get('[role="dialog"]').contains("button", messages.chat.history.new).click();
      cy.contains("button", messages.chat.presets.rewriteForExecutives).click();
      cy.get("textarea").should("have.value", messages.chat.presets.rewriteForExecutives);
    });
  }

  it("renders the template loading status in Arabic", () => {
    cy.mount(
      <NextIntlClientProvider locale="ar" messages={arabicMessages}>
        <TemplatePreviewLoadingState />
      </NextIntlClientProvider>,
    );
    cy.contains('[role="status"]', arabicMessages.loading.template).should("be.visible");
  });
});
