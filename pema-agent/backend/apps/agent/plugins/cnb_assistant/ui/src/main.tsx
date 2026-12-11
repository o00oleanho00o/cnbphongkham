import { CnbPage } from "./page";
import { sdk } from "./sdk";
import "./style.css";

sdk.register("cnb_assistant", {
  section: {title: "CNB Assistant", page: "cnb-assistant"},
  pages: [{id: "cnb-assistant", title: "CNB Assistant", component: CnbPage}],
});
