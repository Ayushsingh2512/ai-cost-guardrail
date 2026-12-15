import {it,expect} from "vitest"
import {layers,scenarios} from "./story"
it("rejects limited and over-budget paths before provider invocation",()=>{
 for(const scenario of scenarios.filter(s=>s.http!==200)){
 expect(scenario.layer).toBeLessThan(layers.findIndex(([name])=>name==="Provider call"))
 }
})
