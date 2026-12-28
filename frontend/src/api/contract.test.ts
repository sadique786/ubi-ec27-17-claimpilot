// The TypeScript types are written by hand, so they could drift from the backend. This
// test compares them with docs/api/openapi.json, the file the backend generates.
// Types do not exist at run time, so it checks what does: the value lists, and the test
// data. The compiler already forces the test data to have exactly the fields of the types.
import { describe, expect, it } from "vitest";
import openApiText from "../../../docs/api/openapi.json?raw";
import { COVERAGE_LABELS, CUSTOMER_STATUS_TEXT } from "../format";
import {
  sampleChatAnswer,
  sampleClaims,
  sampleCustomerClaim,
  sampleDetail,
  sampleHistory,
  sampleMetrics,
  sampleNewClaim,
  samplePhotos,
  samplePolicy,
  sampleRepairers,
  sampleProposal,
  sampleQuality,
  sampleRun,
  sampleRuns,
  sampleSla,
  sampleWaiting,
  sampleWorkload,
} from "../test/fakeBackend";
import {
  ACTIONS,
  CIRCUMSTANCES,
  CLAIM_STATUSES,
  COVER_TYPES,
  DISPOSITIONS,
  DOCUMENTS,
  LOSS_TYPES,
  MEDIA_TYPES,
  ROUTES,
  SLA_STATES,
  SORT_ORDERS,
} from "./types";

interface Schema {
  enum?: string[];
  anyOf?: Schema[];
  properties?: Record<string, Schema>;
}

interface OpenApi {
  components: { schemas: Record<string, Schema> };
  paths: Record<string, { get: { parameters: { name: string; schema: Schema }[] } }>;
}

const openApi = JSON.parse(openApiText) as OpenApi;

// An optional value is described as "one of these, or null".
function valuesOf(schema: Schema | undefined): string[] | undefined {
  return schema?.enum ?? schema?.anyOf?.find((option) => option.enum)?.enum;
}

function fieldsOf(schemaName: string): string[] {
  return Object.keys(openApi.components.schemas[schemaName].properties ?? {}).sort();
}

describe("types.ts agrees with openapi.json", () => {
  const parameters = openApi.paths["/api/v1/claims"].get.parameters;

  it.each([
    ["queue", DISPOSITIONS],
    ["route", ROUTES],
    ["status", CLAIM_STATUSES],
    ["loss_type", LOSS_TYPES],
    ["cover_type", COVER_TYPES],
    ["sla", SLA_STATES],
    ["sort", SORT_ORDERS],
  ])("filter %s has the same values", (name, list) => {
    const parameter = parameters.find((p) => p.name === name);
    expect([...(valuesOf(parameter?.schema) ?? [])].sort()).toEqual([...list].sort());
  });

  it("knows every parameter of the queue", () => {
    const known = ["queue", "route", "status", "loss_type", "cover_type", "sla", "as_of", "q"];
    expect(parameters.map((p) => p.name).sort()).toEqual(
      [...known, "sort", "page", "size"].sort(),
    );
  });

  it("offers every circumstance and loss type on the new claim form", () => {
    const fields = openApi.components.schemas.NewClaim.properties;
    expect(valuesOf(fields?.circumstance)).toEqual(CIRCUMSTANCES);
    expect(valuesOf(fields?.loss_type)).toEqual(LOSS_TYPES);
  });

  it("accepts the same kinds of photo, and has no field for the photo itself", () => {
    const fields = openApi.components.schemas.NewPhoto.properties;
    expect(valuesOf(fields?.media_type)).toEqual(MEDIA_TYPES);
    expect(fieldsOf("NewPhoto")).toEqual([
      "caption",
      "file_name",
      "media_type",
      "sha256",
      "size_bytes",
    ]);
  });

  it("offers every filter of the wording chat", () => {
    const fields = openApi.components.schemas.ChatQuestion.properties;
    expect(Object.keys(fields ?? {}).sort()).toEqual(["cover_type", "document", "question"]);
    expect(valuesOf(fields?.cover_type)).toEqual(COVER_TYPES);
    expect(valuesOf(fields?.document)).toEqual(DOCUMENTS);
  });

  it("offers a team leader every action", () => {
    const fields = openApi.components.schemas.RecommendationOut.properties;
    expect(valuesOf(fields?.final_action)?.sort()).toEqual([...ACTIONS].sort());
  });

  it("has a label for every coverage result", () => {
    const values = valuesOf(openApi.components.schemas.Assessment.properties?.coverage_result);
    expect(Object.keys(COVERAGE_LABELS).sort()).toEqual([...(values ?? [])].sort());
  });

  it("has a sentence for every status that a customer can see", () => {
    const values = valuesOf(openApi.components.schemas.CustomerClaim.properties?.status);
    expect(Object.keys(CUSTOMER_STATUS_TEXT).sort()).toEqual([...(values ?? [])].sort());
  });

  it("asks a customer for the same three facts", () => {
    expect(fieldsOf("ClaimLookup")).toEqual(["claim_id", "policy_no", "registration"]);
  });

  it.each([
    ["CustomerClaim", sampleCustomerClaim()],
    ["ClaimQueueItem", sampleClaims()[0]],
    ["Workload", sampleWorkload()],
    ["WorkloadItem", sampleWorkload().items[0]],
    ["SlaMetrics", sampleSla()],
    ["QueueSla", sampleSla().items[0]],
    ["ClaimDetail", sampleDetail()],
    ["ClaimFacts", sampleDetail().claim],
    ["PolicyOut", sampleDetail().policy],
    ["VehicleOut", sampleDetail().vehicle],
    ["Assessment", sampleDetail().assessment],
    ["IndicatorOut", sampleDetail().assessment?.indicators[0]],
    ["Workflow", sampleDetail().workflow],
    ["AuditItem", sampleHistory()[0]],
    ["PolicyDetail", samplePolicy()],
    ["ClaimPhotos", samplePhotos()],
    ["PhotoOut", samplePhotos().items[0]],
    ["RepairerSuggestion", sampleRepairers()],
    ["SuggestedRepairer", sampleRepairers().items[0]],
    ["NewClaim", sampleNewClaim],
    ["QueueMetrics", sampleMetrics()],
    ["RouteMetrics", sampleMetrics().by_route[0]],
    ["LossTypeMetrics", sampleMetrics().by_loss_type[0]],
    ["MonthMetrics", sampleMetrics().by_month[0]],
    ["QualityReport", sampleQuality()],
    ["RunSummary", sampleQuality().run],
    ["QualityCheck", sampleQuality().checks[0]],
    ["PipelineRunOut", sampleRuns()[0]],
    ["ChatAnswer", sampleChatAnswer()],
    ["Citation", sampleChatAnswer().citations[0]],
    ["SearchedClause", sampleChatAnswer().searched[0]],
    ["AgentRunOut", sampleRun()],
    ["AgentStepOut", sampleRun().steps[0]],
    ["RecommendationOut", sampleProposal()],
    ["CitedClause", sampleProposal().citations[0]],
    ["WaitingItem", sampleWaiting()],
  ])("%s has the same fields", (schemaName, sample) => {
    expect(Object.keys(sample ?? {}).sort()).toEqual(fieldsOf(schemaName));
  });
});
