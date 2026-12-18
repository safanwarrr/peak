import { Suspense } from "react";
import Briefing from "@/components/Briefing";

export default function Page() {
  return (
    <Suspense>
      <Briefing />
    </Suspense>
  );
}
