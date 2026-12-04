import { redirect } from "next/navigation";
import DemoControlsClient from "@/components/DemoControlsClient";
import { requireAuthorizedUser } from "@/lib/auth/server";

export const dynamic = "force-dynamic";

export default async function DemoPage() {
  const authCheck = await requireAuthorizedUser();
  if (!authCheck.ok) {
    redirect("/sign-in");
  }
  return <DemoControlsClient />;
}
