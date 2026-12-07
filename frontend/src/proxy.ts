import { NextResponse, type NextRequest } from "next/server";

/**
 * Route guard (Next 16 proxy.ts replaces middleware.ts).
 * UX gate only — the API enforces real JWT auth on every call:
 * - /dashboard/* without the access_token cookie -> /login?next=<path>
 * - /login or /register WITH a cookie -> /dashboard
 */
export function proxy(request: NextRequest) {
  const token = request.cookies.get("access_token")?.value;
  const { pathname } = request.nextUrl;

  if (pathname.startsWith("/dashboard") && !token) {
    const url = request.nextUrl.clone();
    url.pathname = "/login";
    url.search = "";
    url.searchParams.set("next", pathname);
    return NextResponse.redirect(url);
  }

  if ((pathname === "/login" || pathname === "/register") && token) {
    const url = request.nextUrl.clone();
    url.pathname = "/dashboard";
    url.search = "";
    return NextResponse.redirect(url);
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/dashboard/:path*", "/login", "/register"],
};
