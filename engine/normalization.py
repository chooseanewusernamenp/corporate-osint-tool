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
    def normalize_entity(entity):
        """Normalize common entity names and shared attributes in place."""
        if not isinstance(entity.name, str):
            return entity

        name = " ".join(entity.name.strip().split())

        if entity.type == "Domain":
            try:
                name = Normalizer.normalize_domain(name)
            except (UnicodeError, ValueError):
                pass
        elif entity.type == "IP":
            try:
                name = Normalizer.normalize_ip(name)
            except ValueError:
                pass

        entity.name = name

        if entity.attributes.get("country"):
            entity.attributes["country"] = str(
                entity.attributes["country"]
            ).strip().upper()

        if entity.attributes.get("registration_number") is not None:
            entity.attributes["registration_number"] = str(
                entity.attributes["registration_number"]
            ).strip().upper()

        for key, value in list(entity.attributes.items()):
            if "email" not in key.lower():
                continue
            if isinstance(value, str):
                entity.attributes[key] = Normalizer.normalize_email(value)
            elif isinstance(value, list):
                entity.attributes[key] = [
                    Normalizer.normalize_email(item)
                    if isinstance(item, str) else item
                    for item in value
                ]

        return entity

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