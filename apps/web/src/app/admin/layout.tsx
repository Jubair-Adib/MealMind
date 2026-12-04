import { Suspense } from "react";
import { AdminNav } from "./admin-nav";

/** Staff area: its own navigation, separate from the student app (docs/UI_UX.md §5). */
export default function AdminLayout({ children }: LayoutProps<"/admin">) {
  return (
    <div className="mx-auto flex w-full max-w-7xl flex-1 flex-col lg:flex-row">
      <Suspense fallback={null}>
        <AdminNav />
      </Suspense>
      <div className="min-w-0 flex-1 [&>div]:max-w-none">{children}</div>
    </div>
  );
}
