import { ROUTES } from "../routes";
import type { Classification } from "../types";

export function RouteTag({ route, prefix }: { route: Classification; prefix: string }) {
  return (
    <span className={`tag tag-${route}`}>
      <span className="tag-prefix">{prefix}</span> {ROUTES[route].name}
    </span>
  );
}
