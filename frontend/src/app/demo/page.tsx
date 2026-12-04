import { redirect } from "next/navigation";
import DemoControlsClient from "@/components/DemoControlsClient";
import NotAuthorized from "@/components/NotAuthorized";
import { requireAuthorizedUser } from "@/lib/auth/server";

export const dynamic = "force-dynamic";

export default async function DemoPage() {
  const authCheck = await requireAuthorizedUser();
  if (!authCheck.ok) {
    if (authCheck.status === 401) {
      redirect("/sign-in");
    }
    return <NotAuthorized userId={authCheck.userId} reason={authCheck.detail} />;
  }
  return <DemoControlsClient />;
}
