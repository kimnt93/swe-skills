import { GalleryIndex, GalleryState } from "../gallery/Gallery";
import { Prototype } from "./Prototype";
import { useLocation } from "./router";

export function App() {
  const { path, search } = useLocation();
  const [section, screen, state = ""] = path.split("/").filter(Boolean);
  if (section === "gallery") {
    if (screen === undefined) {
      return <GalleryIndex />;
    }
    return <GalleryState screen={screen} state={state} />;
  }
  return <Prototype path={path} search={search} />;
}
