import { Suspense } from "react";
import { AccountNav } from "./account-nav";

/** Shared account sub-navigation for every /account page. */
export default function AccountLayout({ children }: LayoutProps<"/account">) {
  return (
    <div className="flex flex-1 flex-col">
      <Suspense fallback={null}>
        <AccountNav />
      </Suspense>
      {children}
    </div>
  );
}
