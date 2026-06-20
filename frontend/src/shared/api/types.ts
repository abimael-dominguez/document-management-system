export type ApiErrorCode =
  | "access_denied"
  | "document_not_found"
  | "invalid_intent"
  | "invalid_request"
  | "missing_identity"
  | "model_not_allowed"
  | "review_not_found"
  | "review_write_not_allowed"
  | "invalid_vote_value"
  | "review_self_vote_not_allowed"
  | "review_access_denied"
  | "search_level_not_enabled"
  | "unknown_user"
  | "connection_error"
  | string;

export type TopicRef = {
  topic_id: string;
  topic_name?: string | null;
  topic_slug?: string | null;
};

export type AccessDecision = {
  decision: string;
  reason: string;
  access_level?: string | null;
  override_id?: string | null;
  override_type?: string | null;
  request_id?: string | null;
  request_status?: string | null;
  valid_from?: string | null;
  valid_until?: string | null;
  approved_by?: string | null;
  audit_id?: string | null;
  approval_mode?: string | null;
};

export type CreateAccessRequestRequest = {
  reason: string;
  duration_hours: number;
  requested_access_level?: "READ";
  override_type?: "JUSTIFIED_ACCESS_REQUEST";
};

export type AccessRequest = {
  request_id: string;
  doc_id: string;
  person_id: string;
  status: string;
  requested_access_level: string;
  override_type: string;
  reason: string;
  duration_hours: number;
  created_at: string;
  decided_at?: string | null;
  approved_by?: string | null;
  valid_from?: string | null;
  valid_until?: string | null;
  override_id?: string | null;
  audit_id?: string | null;
  approval_mode: string;
  message: string;
};

export type PersonRef = {
  person_id: string;
  name?: string | null;
  email?: string | null;
  role?: string | null;
};

export type DocumentResult = {
  doc_id: string;
  title: string;
  abstract?: string | null;
  file_name?: string | null;
  url?: string | null;
  file_type?: string | null;
  version?: string | null;
  domain_id?: string | null;
  domain_name?: string | null;
  department_id?: string | null;
  department_name?: string | null;
  collection_id?: string | null;
  collection_name?: string | null;
  sensitivity_level?: string | null;
  compliance_policy?: string | null;
  lifecycle_status?: string | null;
  legal_hold?: boolean | string | null;
  is_externally_visible?: boolean | string | null;
  review_required?: boolean | string | null;
  source_system?: string | null;
  source_path?: string | null;
  encryption_method?: string | null;
  tags?: string[];
  metadata_extra?: Record<string, unknown>;
  query_match_score?: number | null;
  title_content_match_score?: number | null;
  created_at?: string | null;
  last_modified_at?: string | null;
  view_count?: number | null;
  avg_rating?: number | null;
  review_count?: number | null;
  semantic_score?: number | null;
  hybrid_score?: number | null;
  retrieval_sources?: string[];
  topics: TopicRef[];
  owners?: PersonRef[];
  authors?: PersonRef[];
  rank_score: number;
  access: AccessDecision;
  is_redacted?: boolean;
};

export type SearchIntent = {
  intent: string;
  operation?: string | null;
  group_by?: string | null;
  filters?: SearchCapabilityFilters | null;
  topics?: string[];
  domain?: string | null;
  domains?: string[];
  collection?: string | null;
  collections?: string[];
  sensitivity_level?: string | null;
  sensitivity_levels?: string[];
  file_type?: string | null;
  file_types?: string[];
  compliance_policy?: string | null;
  compliance_policies?: string[];
  lifecycle_status?: string | null;
  lifecycle_statuses?: string[];
  source_system?: string | null;
  source_systems?: string[];
  encryption_method?: string | null;
  encryption_methods?: string[];
  tags?: string[];
  legal_hold?: boolean | null;
  is_externally_visible?: boolean | null;
  review_required?: boolean | null;
  doc_id?: string | null;
  review_query?: string | null;
  free_text?: string | null;
  confidence?: number | null;
};

export type SearchCapabilityFilters = {
  topics: string[];
  domain?: string | null;
  domains?: string[];
  collection?: string | null;
  collections?: string[];
  sensitivity_level?: string | null;
  sensitivity_levels?: string[];
  file_type?: string | null;
  file_types?: string[];
  compliance_policy?: string | null;
  compliance_policies?: string[];
  lifecycle_status?: string | null;
  lifecycle_statuses?: string[];
  source_system?: string | null;
  source_systems?: string[];
  encryption_method?: string | null;
  encryption_methods?: string[];
  tags?: string[];
  legal_hold?: boolean | null;
  is_externally_visible?: boolean | null;
  review_required?: boolean | null;
  free_text?: string | null;
};

export type SearchFiltersPayload = Partial<
  Omit<SearchCapabilityFilters, "topics" | "tags">
> & {
  topics?: string[];
  tags?: string[];
};

export type SearchDebugQuery = {
  query_name: string;
  query_language: string;
  query_code: string;
  parameters: Record<string, unknown>;
};

export type SearchExplainPlan = {
  capability: string;
  answer_type: string;
  operation?: string | null;
  group_by?: string | null;
  filters: Record<string, unknown>;
  context_doc_ids: string[];
  query_strategy: string;
  safety: string[];
  execution_steps: string[];
  limitations: string[];
};

export type SearchDebug = {
  prompt: string;
  selected_model?: string | null;
  fallback_strategy?: string | null;
  retrieval_purpose?: string | null;
  explain_plan?: SearchExplainPlan | null;
  executed_query?: SearchDebugQuery | null;
  attempted_queries: SearchDebugQuery[];
  trace_steps?: string[];
};

export type SearchResponse = {
  thread_id?: string | null;
  interpreted_intent?: SearchIntent | null;
  answer_type?: "documents" | "aggregate" | "recommendations" | "guided_limit" | "synthesis" | string;
  results: DocumentResult[];
  aggregate?: SearchAggregate | null;
  recommendations?: GraphRecommendationResponse | null;
  guidance?: SearchGuidance | null;
  applied_filters: Record<string, unknown>;
  fallback_strategy?: string | null;
  blocked_by_policy_count: number;
  model_used?: string | null;
  debug?: SearchDebug | null;
  audit_id?: string | null;
  answer_markdown?: string | null;
  citations?: SearchLevel3Citation[];
  review_insights?: SearchLevel3ReviewInsight[];
  evidence_documents?: SearchLevel3EvidenceDocument[];
  blocked_evidence_count?: number;
  synthesis_mode?: SynthesisMode | null;
  template_version?: string | null;
  stream_status?: SearchLevel3StreamStatus | null;
};

export type AutocompleteSuggestionKind =
  | "domain"
  | "topic"
  | "collection"
  | "sensitivity"
  | "compliance"
  | "source"
  | "file_type"
  | "lifecycle"
  | "tag"
  | "document";

export type AutocompleteSuggestion = {
  kind: AutocompleteSuggestionKind;
  label: string;
  value: string;
  filter_field?: string | null;
  doc_id?: string | null;
  access?: string | null;
};

export type AutocompleteResponse = {
  query: string;
  suggestions: AutocompleteSuggestion[];
  audit_id: string;
  debug: {
    catalog_suggestions: number;
    document_suggestions: number;
    document_search_audit_id?: string | null;
  };
};

export type SearchLevel3StreamStatus = {
  stage: string;
  message: string;
  visible_evidence_count?: number;
  blocked_evidence_count?: number;
  review_insight_count?: number;
};

export type SynthesisMode =
  | "po_discovery"
  | "sales_executive"
  | "finance_executive"
  | "cybersecurity"
  | "architecture_technology"
  | "brief_discovery"
  | "document_recommender";

export type SearchLevel3Citation = {
  citation_id: string;
  doc_id: string;
  title: string;
  is_redacted?: boolean;
  access_decision?: string | null;
};

export type SearchLevel3ReviewInsight = {
  doc_id: string;
  title: string;
  summary_text?: string | null;
  avg_rating: number;
  review_count: number;
  topics: string[];
  status: string;
};

export type SearchLevel3EvidenceDocument = {
  citation_id: string;
  doc_id: string;
  title: string;
  allowed_for_synthesis: boolean;
  is_redacted?: boolean;
  safe_summary?: string | null;
  safe_metadata: Record<string, unknown>;
  scores: Record<string, number | null>;
  retrieval_sources: string[];
};

export type SearchRequest = {
  prompt: string;
  model?: string | null;
  debug: boolean;
  limit: number;
  context_doc_ids?: string[];
  filters?: SearchFiltersPayload;
  filter_mode?: "merge" | "replace";
};

export type SearchLevel3Request = SearchRequest & {
  synthesis_mode: SynthesisMode;
  include_reviews: boolean;
};

export type SearchAggregateRow = {
  key?: string | null;
  label: string;
  value: number;
  blocked_by_policy_count?: number;
};

export type SearchAggregate = {
  title: string;
  summary: string;
  operation: "count" | "breakdown" | "top" | "coverage" | string;
  group_by?: string | null;
  total_visible: number;
  rows: SearchAggregateRow[];
};

export type SearchGuidance = {
  title: string;
  message: string;
  suggested_prompts: string[];
};

export type CatalogContext = {
  intents: string[];
  topics: TopicRef[];
  domains: Array<{ domain_id: string; domain_name: string }>;
  collections: Array<{ collection_id: string; collection_name: string }>;
  departments: Array<{ dept_id: string; dept_name: string }>;
  sensitivity_levels: string[];
  file_types: string[];
  compliance_policies: string[];
  lifecycle_statuses: string[];
  source_systems: string[];
  encryption_methods: string[];
  tags: string[];
};

export type ModelConfig = {
  default_model: string;
  synthesis_default_model?: string | null;
  allowed_models: string[];
};

export type HealthResponse = {
  status?: string;
  [key: string]: unknown;
};

export type ReviewVoteValue = "HELPFUL" | "NOT_HELPFUL";
export type ReviewSort = "most_helpful" | "most_recent" | "highest_rating" | "lowest_rating";
export type ReviewReportReason = "SENSITIVE_CONTENT" | "INCORRECT" | "OBSOLETE" | "INAPPROPRIATE" | "OTHER";

export type GraphRecommendationRequest = {
  seed_doc_ids: string[];
  excluded_doc_ids: string[];
  limit?: number;
  debug?: boolean;
};

export type GraphRecommendation = {
  document: DocumentResult;
  shared_topic_count: number;
  jaccard_score: number;
  cosine_score: number;
  recommender_score: number;
  recommendation_type: "Contexto ampliado" | "Relacionado directo" | string;
  shared_topics: TopicRef[];
  differentiator_topics: TopicRef[];
};

export type GraphRecommendationResponse = {
  recommendations: GraphRecommendation[];
  blocked_by_policy_count: number;
  debug?: {
    executed_query?: SearchDebugQuery | null;
  } | null;
};

export type ReviewAuthor = {
  person_id: string;
  name?: string | null;
};

export type ReviewTopic = {
  review_topic_id: string;
  topic_name: string;
  topic_slug?: string | null;
  topic_type?: string | null;
  mention_count: number;
};

export type ReviewSummary = {
  summary_id?: string | null;
  summary_text?: string | null;
  generated_at?: string | null;
  source?: string | null;
  status: string;
  model_version?: string | null;
};

export type RatingBucket = {
  rating: number;
  count: number;
};

export type Review = {
  review_id: string;
  doc_id: string;
  reviewer: ReviewAuthor;
  rating: number;
  review_text: string;
  reviewed_at: string;
  updated_at?: string | null;
  review_source: string;
  review_status: string;
  helpful_count: number;
  not_helpful_count: number;
  review_score: number;
  current_user_vote?: ReviewVoteValue | null;
  topics: ReviewTopic[];
};

export type DocumentReviews = {
  doc_id: string;
  avg_rating: number;
  review_count: number;
  rating_distribution: RatingBucket[];
  summary: ReviewSummary;
  topics: ReviewTopic[];
  reviews: Review[];
  next_cursor?: string | null;
};

export type CreateReviewRequest = {
  rating: number;
  review_text: string;
};

export type CreateReviewReportRequest = {
  reason_type: ReviewReportReason;
  reason: string;
};

export type ReviewReport = {
  report_id: string;
  review_id: string;
  doc_id: string;
  reporter_person_id: string;
  reason_type: ReviewReportReason;
  reason: string;
  status: string;
  created_at: string;
};
