import { Suspense } from "react";
import { AccountNav } from "./account-nav";

/**
 * Account area: settings-style layout. Phones get scrollable section tabs; from lg a sticky
 * section list sits beside the page, which is left-aligned next to it.
 */
export default function AccountLayout({ children }: LayoutProps<"/account">) {
  return (
    <div className="mx-auto flex w-full max-w-(--container) flex-1 flex-col lg:grid lg:grid-cols-[14rem_minmax(0,1fr)] lg:gap-6 lg:px-4">
      <Suspense fallback={null}>
        <AccountNav />
      </Suspense>
      <div className="min-w-0 lg:[&>div]:mx-0 lg:[&>div]:px-0">{children}</div>
    </div>
  );
}
