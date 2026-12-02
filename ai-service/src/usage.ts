export interface UsageSample {
  provider: string;
  model: string;
  input: number;
  output: number;
  cacheRead: number;
  cacheWrite: number;
  totalTokens: number;
}

export interface ModelUsage {
  provider: string;
  model: string;
  requests: number;
  input_tokens: number;
  output_tokens: number;
  cache_read_tokens: number;
  cache_write_tokens: number;
  total_tokens: number;
}

function toInt(value: number | undefined): number {
  return Number.isFinite(value) ? Math.max(0, Math.round(value as number)) : 0;
}

export interface AggregatedMessageMeta {
  stopReason?: string;
}

export interface UsageAggregator {
  add: (sample: UsageSample, meta?: AggregatedMessageMeta) => void;
  snapshot: () => ModelUsage[];
}

export function createUsageAggregator(): UsageAggregator {
  const buckets = new Map<string, ModelUsage>();
  return {
    add(sample, meta) {
      // 错误消息的 usage 为 0，跳过以避免失败调用被按次计费。
      if (meta?.stopReason === "error") return;
      const key = `${sample.provider}/${sample.model}`;
      const bucket = buckets.get(key) ?? {
        provider: sample.provider,
        model: sample.model,
        requests: 0,
        input_tokens: 0,
        output_tokens: 0,
        cache_read_tokens: 0,
        cache_write_tokens: 0,
        total_tokens: 0,
      };
      bucket.requests += 1;
      bucket.input_tokens += toInt(sample.input);
      bucket.output_tokens += toInt(sample.output);
      bucket.cache_read_tokens += toInt(sample.cacheRead);
      bucket.cache_write_tokens += toInt(sample.cacheWrite);
      bucket.total_tokens += toInt(sample.totalTokens);
      buckets.set(key, bucket);
    },
    snapshot: () => [...buckets.values()],
  };
}
