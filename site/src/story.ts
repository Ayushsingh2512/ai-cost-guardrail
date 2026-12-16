import {layers} from "../../shared/slabs";
export {layers};
export const scenarios = [
  {
    name: "Allowed",
    status: "Completed",
    http: 200,
    layer: 4,
    detail: "The provider responds. Actual cost replaces the reservation.",
  },
  {
    name: "Rate limited",
    status: "Blocked",
    http: 429,
    layer: 1,
    detail:
      "The tenant hit its rate limit. The request stops before budget reservation.",
  },
  {
    name: "Over budget",
    status: "Blocked",
    http: 400,
    layer: 2,
    detail:
      "Available budget cannot cover the reservation. The provider call is skipped.",
  },
  {
    name: "RAG query",
    status: "Answered",
    http: 200,
    layer: 4,
    detail:
      "Embed the query, retrieve context, then generate an answer with citations, timings and total cost.",
  },
];
export const num = (i: number) => String(i + 1).padStart(2, "0");
export type Pose = {
  chapter: number;
  scenario: number;
  highlight: number;
  reduced: boolean;
};
