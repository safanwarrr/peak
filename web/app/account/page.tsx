import { Suspense } from "react";
import Account from "@/components/Account";

export const metadata = { title: "Your alerts · Peak" };

export default function Page() {
  return (
    <Suspense>
      <Account />
    </Suspense>
  );
}
