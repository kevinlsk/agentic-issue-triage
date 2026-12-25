module "network" {
  source             = "./modules/network"
  name_prefix        = var.name_prefix
  availability_zones = coalesce(var.availability_zones, ["${var.aws_region}a", "${var.aws_region}b"])
}

module "observability" {
  source                      = "./modules/observability"
  name_prefix                 = var.name_prefix
  otel_exporter_otlp_endpoint = var.otel_exporter_otlp_endpoint
}

module "database" {
  source                   = "./modules/database"
  name_prefix              = var.name_prefix
  vpc_id                   = module.network.vpc_id
  private_subnet_ids       = module.network.private_subnet_ids
  api_security_group_id    = module.network.api_security_group_id
  worker_security_group_id = module.network.worker_security_group_id
  demo_mode                = var.demo_mode
}

module "compute" {
  source                      = "./modules/compute"
  name_prefix                 = var.name_prefix
  aws_region                  = var.aws_region
  vpc_id                      = module.network.vpc_id
  private_subnet_ids          = module.network.private_subnet_ids
  public_subnet_ids           = module.network.public_subnet_ids
  api_security_group_id       = module.network.api_security_group_id
  worker_security_group_id    = module.network.worker_security_group_id
  alb_security_group_id       = module.network.alb_security_group_id
  database_secret_arn         = module.database.database_secret_arn
  api_log_group_name          = module.observability.api_log_group_name
  worker_log_group_name       = module.observability.worker_log_group_name
  api_log_group_arn           = module.observability.api_log_group_arn
  worker_log_group_arn        = module.observability.worker_log_group_arn
  bedrock_embedding_model_arn = var.bedrock_embedding_model_arn
  bedrock_triage_model_arn    = var.bedrock_triage_model_arn
  otel_exporter_otlp_endpoint = module.observability.otel_exporter_otlp_endpoint
  container_image             = var.container_image
}
