output "dns_name" {
  value = aws_lb.this.dns_name
}

output "url" {
  value = "${var.certificate_arn != null ? "https" : "http"}://${aws_lb.this.dns_name}"
}

output "security_group_id" {
  value = aws_security_group.alb.id
}

output "target_group_arn" {
  value = aws_lb_target_group.app.arn
}

output "listener_arns" {
  value = concat([aws_lb_listener.http.arn], aws_lb_listener.https[*].arn)
}
