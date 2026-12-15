import { redirect } from "next/navigation";
import { isAuthDisabled } from "@/utils/auth";
import { requireAdminSession } from "@/utils/serverAuth";
import AdminPanel from "./AdminPanel";

export const metadata = {
  title: "Admin | Presenton",
};

export default async function AdminPage() {
  // User management needs real accounts; with auth disabled there are none.
  if (isAuthDisabled()) {
    redirect("/settings");
  }
  await requireAdminSession();
  return <AdminPanel />;
}
