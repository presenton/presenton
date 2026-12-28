"use client";

import { useEffect, type RefObject } from "react";

import { loadChartBrowserRuntime } from "@/lib/chart-browser";

// Slide exports are captured at a 2x device scale. Charts drawn into a 1x
// canvas backing store get upscaled and look blurred in the exported deck.
const SMART_CHART_DEVICE_PIXEL_RATIO = 2;

export function useSmartChartInjection({
  html,
  instanceId,
  domRevision,
  containerRef,
}: {
  html: string;
  instanceId: string;
  domRevision?: string | number;
  containerRef: RefObject<HTMLDivElement | null>;
}) {
  useEffect(() => {
    let cancelled = false;
    let paintFrame: number | undefined;
    let destroyRenderedCharts: (() => void) | undefined;

    const renderCharts = async () => {
      const container = containerRef.current;
      if (!container || !html) return;

      try {
        const { Chart } = await loadChartBrowserRuntime();
        if (cancelled) return;

        destroyRenderedCharts = () => {
          container.querySelectorAll<HTMLCanvasElement>("canvas").forEach((canvas) => {
            Chart.getChart(canvas)?.destroy();
          });
        };
        destroyRenderedCharts();
        document
          .querySelectorAll(`script[data-smart-chart-instance="${instanceId}"]`)
          .forEach((script) => script.remove());

        const rootId = JSON.stringify(instanceId);
        const sourceDocument = new DOMParser().parseFromString(html, "text/html");
        sourceDocument.querySelectorAll<HTMLScriptElement>("script").forEach((source) => {
          const sourceCode = source.textContent?.trim();
          if (!sourceCode) return;

          const script = document.createElement("script");
          script.dataset.smartChartInstance = instanceId;
          script.textContent = `
            try {
              (function () {
                var rootId = ${rootId};
                var root = Array.from(document.querySelectorAll('[data-smart-slide-instance]'))
                  .find(function (element) {
                    return element.getAttribute('data-smart-slide-instance') === rootId;
                  });
                if (!root) return;
                var realDocument = document;
                var scopedDocument = Object.create(realDocument);
                scopedDocument.querySelector = root.querySelector.bind(root);
                scopedDocument.querySelectorAll = root.querySelectorAll.bind(root);
                scopedDocument.getElementById = function (id) {
                  try {
                    var escapedId = window.CSS && CSS.escape
                      ? CSS.escape(id)
                      : String(id).replace(/([^a-zA-Z0-9_-])/g, '\\\\$1');
                    return root.querySelector('#' + escapedId);
                  } catch (_) {
                    return null;
                  }
                };
                scopedDocument.getElementsByClassName = root.getElementsByClassName.bind(root);
                scopedDocument.getElementsByTagName = root.getElementsByTagName.bind(root);
                scopedDocument.addEventListener = function (type, listener, options) {
                  if (type === 'DOMContentLoaded' && typeof listener === 'function') {
                    queueMicrotask(function () {
                      listener.call(realDocument, new Event('DOMContentLoaded'));
                    });
                    return;
                  }
                  return realDocument.addEventListener(type, listener, options);
                };
                scopedDocument.removeEventListener = realDocument.removeEventListener.bind(realDocument);
                Object.defineProperty(scopedDocument, 'readyState', {
                  configurable: true,
                  get: function () { return 'complete'; }
                });
                Object.defineProperty(scopedDocument, 'body', {
                  configurable: true,
                  get: function () { return root; }
                });
                var realChart = window.Chart;
                var chartConstructor = realChart;
                if (realChart && typeof Proxy === 'function') {
                  try {
                    chartConstructor = new Proxy(realChart, {
                      construct: function (target, args) {
                        var config = args[1];
                        if (config && typeof config === 'object') {
                          var options = config.options;
                          if (!options || typeof options !== 'object') {
                            options = config.options = {};
                          }
                          if (options.devicePixelRatio == null) {
                            options.devicePixelRatio = ${SMART_CHART_DEVICE_PIXEL_RATIO};
                          }
                        }
                        return Reflect.construct(target, args);
                      }
                    });
                  } catch (_) {
                    chartConstructor = realChart;
                  }
                }
                var previousWindowChart = window.Chart;
                try {
                  window.Chart = chartConstructor;
                  (function (document, Chart, ChartDataLabels) {
                    ${sourceCode}
                  })(scopedDocument, chartConstructor, window.ChartDataLabels);
                } finally {
                  window.Chart = previousWindowChart;
                }
              })();
            } catch (error) {
              console.error('Smart slide chart failed to render', error);
            }
          `;
          document.body.appendChild(script);
        });

        paintFrame = window.requestAnimationFrame(() => {
          if (cancelled) return;
          container.querySelectorAll<HTMLCanvasElement>("canvas").forEach((canvas) => {
            const chart = Chart.getChart(canvas);
            if (!chart) return;
            chart.update("none");
            canvas.dataset.presentonChartRendered = "true";
          });
        });
      } catch (error) {
        console.error("Could not initialize Smart slide charts", error);
      }
    };

    void renderCharts();

    return () => {
      cancelled = true;
      if (paintFrame !== undefined) window.cancelAnimationFrame(paintFrame);
      destroyRenderedCharts?.();
      document
        .querySelectorAll(`script[data-smart-chart-instance="${instanceId}"]`)
        .forEach((script) => script.remove());
    };
  }, [containerRef, domRevision, html, instanceId]);
}
