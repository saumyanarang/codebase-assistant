import type { Metadata } from "next";
import { Demo } from "@/components/demo/demo";

export const metadata: Metadata = {
  title: "Demo · Codebase Assistant",
  description: "Real questions about this project’s own code, answered with sources.",
};

export default function DemoPage() {
  return <Demo />;
}
