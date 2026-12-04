import { auth } from "@/lib/auth/server";

export const middleware = auth.middleware({
  loginUrl: "/sign-in",
});

export const config = {
  matcher: ["/", "/incidents/:path*", "/demo/:path*"],
};
