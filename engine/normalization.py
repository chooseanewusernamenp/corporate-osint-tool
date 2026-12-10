import hashlib


class Normalizer:

    @staticmethod
    def normalize_domain(value: str) -> str:
        value = value.strip().lower()
        value = value.rstrip(".")
        return value.encode("idna").decode("ascii")

    @staticmethod
    def normalize_ip(value: str) -> str:
        import ipaddress
        return str(ipaddress.ip_address(value.strip()))

    @staticmethod
    def normalize_email(value: str) -> str:
        return value.strip().lower()


    @staticmethod
    def make_id(entity_type: str, value: str) -> str:

        entity_type = entity_type.lower()

        if entity_type == "domain":
            value = Normalizer.normalize_domain(value)
            return f"domain:{value}"

        if entity_type == "ip":
            value = Normalizer.normalize_ip(value)
            return f"ip:{value}"

        if entity_type == "email":
            value = Normalizer.normalize_email(value)
            return f"email:{value}"

        digest = hashlib.sha256(
            value.encode("utf-8")
        ).hexdigest()

        return f"{entity_type}:{digest}"