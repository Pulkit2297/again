CREATE TABLE IF NOT EXISTS verification_requests (
  id UUID PRIMARY KEY,
  submitter TEXT NOT NULL,
  claim_text TEXT NOT NULL,
  claim_hash TEXT NOT NULL,
  truth_score NUMERIC(10, 4) NOT NULL,
  proof_commitment TEXT NOT NULL,
  onchain_tx_hash TEXT,
  created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_logs (
  id BIGSERIAL PRIMARY KEY,
  request_id UUID NOT NULL,
  service_name TEXT NOT NULL,
  event_type TEXT NOT NULL,
  payload JSONB NOT NULL,
  created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS datasets (
  id BIGSERIAL PRIMARY KEY,
  dataset_id TEXT NOT NULL,
  version TEXT NOT NULL,
  endpoint TEXT NOT NULL,
  source_category TEXT NOT NULL,
  reliability_weight NUMERIC(5, 4) NOT NULL,
  data JSONB NOT NULL,
  active BOOLEAN DEFAULT TRUE,
  created_at TIMESTAMP DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_datasets_unique_version
  ON datasets(dataset_id, version);

INSERT INTO datasets (dataset_id, version, endpoint, source_category, reliability_weight, data)
VALUES
(
  'world_bank_population',
  'v2025.1',
  'https://api.worldbank.org/v2/country',
  'government_api',
  0.9400,
  '{
    "records": {
      "india_population_2023": 1428627663,
      "united_states_population_2023": 339996563
    }
  }'::jsonb
),
(
  'imf_macro_db',
  'v2025.2',
  'https://api.imf.org/macro',
  'financial_data',
  0.9100,
  '{
    "records": {
      "india_gdp_usd_trillion_2023": 3.57,
      "united_states_gdp_usd_trillion_2023": 27.36
    }
  }'::jsonb
),
(
  'who_health_stats',
  'v2024.3',
  'https://api.who.int/gho',
  'statistical_database',
  0.9000,
  '{
    "records": {
      "india_life_expectancy_2022": 67.2,
      "united_states_life_expectancy_2022": 77.5
    }
  }'::jsonb
),
(
  'nasa_planetary',
  'v2025.1',
  'https://api.nasa.gov/planetary',
  'scientific_repository',
  0.9600,
  '{
    "records": {
      "earth_orbits_sun": true,
      "jupiter_largest_planet": true,
      "speed_of_light_km_s": 299792
    }
  }'::jsonb
)
ON CONFLICT DO NOTHING;
