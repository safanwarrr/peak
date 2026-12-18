import { redirect } from "next/navigation";

// the old demo QR page: alerts now start with a Peak account
export default function Join() {
  redirect("/signup");
}
