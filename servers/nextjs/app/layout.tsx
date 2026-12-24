import type { Metadata } from "next";
import "./globals.css";
import "./motion.css";
import "katex/dist/katex.min.css";
import { NextIntlClientProvider } from "next-intl";
import { getLocale, getMessages } from "next-intl/server";
import { getLocaleDir } from "@/i18n/config";
import { Providers } from "./providers";
import { AppDirectionProvider } from "@/components/AppDirectionProvider";
import MixpanelInitializer from "./MixpanelInitializer";
import { Toaster } from "@/components/ui/sonner";
import TailwindBrowserRuntime from "@/components/runtime/TailwindBrowserRuntime";

const TOAST_TOP_OFFSET = 76;

export const metadata: Metadata = {
  metadataBase: new URL("https://presenton.ai"),
  title: "Presenton - Open Source AI presentation generator",
  description:
    "Open-source AI presentation generator with custom layouts, multi-model support (OpenAI, Gemini, Ollama), and PDF/PPTX export. A free Gamma alternative.",
  keywords: [
    "AI presentation generator",
    "data storytelling",
    "data visualization tool",
    "AI data presentation",
    "presentation generator",
    "data to presentation",
    "interactive presentations",
    "professional slides",
  ],
  openGraph: {
    title: "Presenton - Open Source AI presentation generator",
    description:
      "Open-source AI presentation generator with custom layouts, multi-model support (OpenAI, Gemini, Ollama), and PDF/PPTX export. A free Gamma alternative.",
    url: "https://presenton.ai",
    siteName: "Presenton",
    images: [
      {
        url: "https://presenton.ai/presenton-feature-graphics.png",
        width: 1200,
        height: 630,
        alt: "Presenton Logo",
      },
    ],
    type: "website",
    locale: "en_US",
  },
  alternates: {
    canonical: "https://presenton.ai",
  },
  twitter: {
    card: "summary_large_image",
    title: "Presenton - Open Source AI presentation generator",
    description:
      "Open-source AI presentation generator with custom layouts, multi-model support (OpenAI, Gemini, Ollama), and PDF/PPTX export. A free Gamma alternative.",
    images: ["https://presenton.ai/presenton-feature-graphics.png"],
  },
};

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const [locale, messages] = await Promise.all([getLocale(), getMessages()]);
  const dir = getLocaleDir(locale);

  return (
    <html lang={locale} dir={dir}>
      <body className="antialiased">
        <NextIntlClientProvider locale={locale} messages={messages}>
          <AppDirectionProvider dir={dir}>
            <Providers>
              <MixpanelInitializer>

                {children}

              </MixpanelInitializer>
            </Providers>
            {/* Below the page headers (68px app bars, the Settings summary pill and the
                header controls) so toasts don't cover them. */}
            <Toaster
              position="top-center"
              offset={{ top: TOAST_TOP_OFFSET }}
              mobileOffset={{ top: TOAST_TOP_OFFSET }}
            />
          </AppDirectionProvider>
        </NextIntlClientProvider>
        <TailwindBrowserRuntime />
      </body>
    </html>
  );
}
