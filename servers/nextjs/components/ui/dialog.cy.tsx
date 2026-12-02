import React from "react";
import { NextIntlClientProvider } from "next-intl";

import "@/app/globals.css";
import "@/app/motion.css";
import arabicMessages from "@/messages/ar.json";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "@/components/ui/dialog";

describe("DialogContent", () => {
  afterEach(() => {
    cy.document().then((document) => {
      document.documentElement.removeAttribute("dir");
    });
  });

  it("stays centered when another Tailwind runtime defines translate", () => {
    cy.viewport(1920, 1080);

    cy.document().then((document) => {
      const style = document.createElement("style");
      style.textContent = `
        [data-cy="dialog-content"] {
          translate: -50% -50%;
        }
      `;
      document.head.appendChild(style);
    });

    cy.mount(
      <Dialog open>
        <DialogContent data-cy="dialog-content">
          <DialogTitle>Keyboard shortcuts</DialogTitle>
          <DialogDescription>Dialog positioning regression test.</DialogDescription>
        </DialogContent>
      </Dialog>,
    );

    cy.get('[data-cy="dialog-content"]')
      .should("be.visible")
      .and("have.css", "translate", "none")
      .should(($dialog) => {
        const bounds = $dialog[0].getBoundingClientRect();

        expect(bounds.left).to.be.greaterThan(-1);
        expect(bounds.top).to.be.greaterThan(-1);
        expect(bounds.right).to.be.lessThan(1921);
        expect(bounds.bottom).to.be.lessThan(1081);
        expect(bounds.left + bounds.width / 2).to.be.closeTo(960, 3);
        expect(bounds.top + bounds.height / 2).to.be.closeTo(540, 3);
      });
  });

  it("centers the RTL dialog and puts its localized close button at the end", () => {
    cy.viewport(1920, 1080);
    cy.document().then((document) => {
      document.documentElement.dir = "rtl";
    });
    cy.mount(
      <NextIntlClientProvider locale="ar" messages={arabicMessages}>
        <Dialog open>
          <DialogContent data-cy="dialog-content">
            <DialogTitle>اختصارات لوحة المفاتيح</DialogTitle>
            <DialogDescription>إعدادات الاختصارات</DialogDescription>
          </DialogContent>
        </Dialog>
      </NextIntlClientProvider>,
    );

    cy.get('[data-cy="dialog-content"]').should(($dialog) => {
      const dialog = $dialog[0].getBoundingClientRect();
      const closeButton = $dialog.find("button")[0];
      expect(closeButton.textContent).to.equal(arabicMessages.common.close);
      expect(closeButton.getBoundingClientRect().left - dialog.left).to.be.closeTo(16, 2);
      expect(dialog.left + dialog.width / 2).to.be.closeTo(960, 3);
    });
  });
});
