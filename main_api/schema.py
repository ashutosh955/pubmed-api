

from marshmallow import fields, Schema, post_dump, pre_dump


class eachCUISchema(Schema):
    """
    Schema for individual CUI (Concept Unique Identifier) items.
    """
    class Meta:
        ordered = True

    string = fields.String(attribute="string")
    cui = fields.String(attribute="cui")


class CUISchema(Schema):
    """
    Schema for categorized CUI data associated with an article.
    Organizes concepts into medical/biological categories.
    """
    class Meta:
        ordered = True
    laboratory_procedure = fields.List(fields.Nested(eachCUISchema), dump_default=[])
    therapeutic_procedure = fields.List(fields.Nested(eachCUISchema), dump_default=[])
    health_care_activity = fields.List(fields.Nested(eachCUISchema), dump_default=[])
    other_procedures = fields.List(fields.Nested(eachCUISchema), attribute="procedures")
    pharmacologic_substance = fields.List(fields.Nested(eachCUISchema), dump_default=[])
    antibiotic = fields.List(fields.Nested(eachCUISchema), dump_default=[])
    clinical_drug = fields.List(fields.Nested(eachCUISchema), dump_default=[])
    other_substances = fields.List(fields.Nested(eachCUISchema), attribute="substances")
    conditions = fields.List(fields.Nested(eachCUISchema))
    body = fields.List(fields.Nested(eachCUISchema))
    cell = fields.List(fields.Nested(eachCUISchema))
    gene = fields.List(fields.Nested(eachCUISchema))
    function = fields.List(fields.Nested(eachCUISchema))
    organism = fields.List(fields.Nested(eachCUISchema))
    device = fields.List(fields.Nested(eachCUISchema))
    other = fields.List(fields.Nested(eachCUISchema))
    type = fields.List(fields.Nested(eachCUISchema))

class NameSchema(Schema):
    """
    Schema for author name parts.
    """
    class Meta:
        ordered = True
    first_name = fields.String()
    middle_name = fields.String()
    last_name = fields.String()

class AddressSchema(Schema):
    """
    Schema for physical address details (used in NPI data).
    """
    class Meta:
        ordered = True
    country_code = fields.String()
    state = fields.String()
    city = fields.String()

class OrganizationSchema(Schema):
    """
    Schema for organization details (used in NPI data).
    """
    class Meta:
        ordered = True
    organization_name = fields.String()
    state = fields.String()
    city = fields.String()

class AuthorSchema(Schema):
    """
    Schema for author details, including NPI information if available.
    """
    class Meta:
        ordered = True
    author = fields.String()
    npi = fields.String()
    author_name = fields.String()
    parsed_name = fields.Nested(NameSchema)
    address = fields.List(fields.Nested(AddressSchema))
    organization = fields.List(fields.Nested(OrganizationSchema))
    department = fields.List(fields.String)

class ArticleSchema(Schema):
    """
    Schema for a research article.
    Includes metadata like PMID, title, year, authors, and categorized concepts (CUIs).
    """
    class Meta:
        ordered = True

    pmid = fields.Integer(attribute="pmid")
    title = fields.String(attribute="title")
    publication_year = fields.String(attribute="publication_year")
    authors = fields.List(fields.Nested(AuthorSchema))
    url = fields.URL(attribute="url")
    cuis = fields.Nested(CUISchema)


class ConceptSchema(Schema):
    """
    Schema for a concept search result item.
    """
    class Meta:
        ordered = True

    cui = fields.String(attribute="cui")
    term = fields.String(attribute="term")
    tui = fields.String(attribute="tui")
    score = fields.Float(attribute="score")


class ArticlesDataSchema(Schema):
    """
    Schema for a list of articles (search response).
    """
    class Meta:
        ordered = True

    items = fields.List(fields.Nested(ArticleSchema))


class ConceptsDataSchema(Schema):
    """
    Schema for a list of concepts (search response).
    """
    class Meta:
        ordered = True

    items = fields.List(fields.Nested(ConceptSchema))
