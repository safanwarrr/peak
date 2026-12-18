import { Suspense } from "react";
import ResetForm from "@/components/ResetForm";

export const metadata = { title: "Forgot password · Peak" };

export default function Page() {
  return (
    <Suspense>
      <ResetForm mode="forgot" />
    </Suspense>
  );
}
