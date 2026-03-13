"""
API for specialties.
"""
import logging

# Import necessary Flask extensions and utils
from flask_restx import Resource, Namespace, inputs
from flask_jwt_extended import jwt_required
from flask_apispec import doc, use_kwargs
from flask_apispec.views import MethodResource
from ...extensions import api
from ..shared.pagination import SpecParser
from webargs import fields

import os

# Import custom modules and schemas
from ..api_spec import custom_marshal_with
from .schema import ArticlesDataSchema, ConceptsDataSchema
from .query import QueryWithCUI
from ..query_physician.schema import NPIDataSchema


logger = logging.getLogger(__name__)

# Initialize the query object with configuration
QUERY_CUI = QueryWithCUI(os.path.dirname(__file__) + "/config.json")

# Define namespace for Research Articles
articles_ns = Namespace(
    'New Scholar',
    description='Endpoints for searching for research articles',
    path='/new_scholar',
)

# Initialize parser for request arguments
parser = SpecParser()
parser.add_argument('query', location='args', required=True,
                    help='Elastic search using a string input and returning a list of relevant articles. The input string can consist of one or multiple concepts, which can optionally be separated by a semicolon.')
# Weighting parameters for search ranking
parser.add_argument('title_boost', location='args', required=False, default=2000, type=int,
                    help='Weight boost for matches in the title')
parser.add_argument('author_boost', location='args', required=False, default=1000, type=int,
                    help='Weight boost for matches in author names')
parser.add_argument('phrase_boost', location='args', required=False, default=200, type=int,
                    help='Weight boost for exact phrase matches')
parser.add_argument('max_word_weight', location='args', required=False, default=100, type=int,
                    help='Maximum weight assigned to a single word')
parser.add_argument('cui_boost', location='args', required=False, default=1, type=int,
                    help='Weight boost for Concept Unique Identifier (CUI) matches')
parser.add_argument('abstract_weight', location='args', required=False, default=0.5, type=float,
                    help='Weight for matches in the abstract')
parser.add_argument('keyword_weight', location='args', required=False, default=0.75, type=float,
                    help='Weight for matches in keywords')
# Filters/Flags for specific procedure types
parser.add_argument('laboratory_procedure', location='args', required=False, default=False, type=inputs.boolean,
                    help='Filter for laboratory procedures')
parser.add_argument('therapeutic_procedure', location='args', required=False, default=False, type=inputs.boolean,
                    help='Filter for therapeutic procedures')
parser.add_argument('diagnostic_procedure', location='args', required=False, default=False, type=inputs.boolean,
                    help='Filter for diagnostic procedures')
# Filters for publication year and impact factor (h-index proxy)
parser.add_argument('number_of_years', location='args', required=False, default=23, type=int,
                    help='Number of recent years to include')
parser.add_argument('hlowest', location='args', required=False, default=0, type=int,
                    help='Minimum h-index filter')
parser.add_argument('hhighest', location='args', required=False, default=1200, type=int,
                    help='Maximum h-index filter')
@articles_ns.route('/', strict_slashes=False)
@articles_ns.doc(security='Bearer')
class SearchArticles(Resource, MethodResource):
    """
    Controller for the articles endpoints.
    """
    @doc(
        security=[{'Bearer': []}],
        tags=['Scholar'],
        summary='Scholar',
        description=(
            # '>Research Articles endpoint displays a list of published articles related to the topics that a user is searching.\n>\n'
            'The Scholar endpoint presents a compilation of scholarly articles that are relevant to the keywords or topics that the user inputs. Each article is annotated with biomedical concepts. Each concept is identified by its UMLS identifier (CUI) and semantic type (examples of semantic types include conditions, procedures, and substances).\n\n'
            'This endpoint enables the creation of either a biomedical literature search platform or a personalized news feed application for its users. Our database of research articles is refreshed daily to ensure the most current information is available.\n\n'
            'Our elastic search allows users to search using one or multiple concepts. There are two methods for searching using multiple concepts: (1) by entering all the concepts in a single query, or (2) for a more specific search, separating each concept with a semicolon (“;”).\n\n'
            'For instance, the endpoint can be used to display a list of recent articles that pertain to therapeutic areas, conditions, procedures, drugs, genes, or certain clinical study types. An example use-case would be a user who is interested in both prostate cancer and immunotherapy and queries “prostate cancer; immunotherapy”.\n\n'
            # '>The endpoint allows you to build new applications to learn more about specific biomedical research. Our research article database is updated daily.\n\n'
            # 'Using our elastic search, a user can search either a single concept or a combination of concepts. There are two ways that a user can search a combination of concepts: (1) a user can simply link all concepts into a single query string; (2) for a more precise search, a user can separate multiple concepts with “AND” operators, by simply adding a semicolon (“;”) between them.\n\n'
            # '__Example use-case:__ Display a list of recent articles related to a given therapeutic area, condition, procedure, drug, gene or other biomedical concept.\n\n'
            # 'For example, a user interested in lung cancer and immunotherapy can query “lung cancer immunotherapy”. Alternatively, for a more precise search, a user can enter this query “lung cancer; immunotherapy”.\n\n'
        )
    )
    @use_kwargs(parser.params, location='query')
    @articles_ns.response(404, 'No specialty found.')
    @custom_marshal_with(ArticlesDataSchema)
    @jwt_required()
    @api.doc(parser=parser)
    def get(self, **kwargs):
        """
        Search for Scholars

        :return: A list of articles.
        """
        args = parser.parse_args()
        query = args.get('query')
        return {"items": QUERY_CUI.search(query, 1, 10,
                                              args.get('laboratory_procedure'), args.get('therapeutic_procedure'), args.get('diagnostic_procedure'),
                                              args.get('number_of_years'), args.get('hlowest'), args.get('hhighest'),
                                              args.get('title_boost'), args.get('author_boost'), args.get('phrase_boost'), args.get('max_word_weight'), args.get('cui_boost'), args.get('abstract_weight'), args.get('keyword_weight')
                                        )}


# Define namespace for Concepts
cui_ns = Namespace(
    'New Concepts',
    description='Endpoints for searching for concepts',
    path='/new_concept',
)

# Initialize parser for CUI/Concept search
parser_cui = SpecParser()
parser_cui.add_argument('query', location='args', required=True,
                        help='Elastic search using a string input and returning a list of relevant concepts. The input string can consist of one or multiple concepts, which can optionally be separated by a semicolon for a more precise search.')


@cui_ns.route('/', strict_slashes=False)
@cui_ns.doc(security='Bearer')
class SearchCuis(Resource, MethodResource):
    """
    Controller for the CUIs endpoints.
    """
    @doc(
        security=[{'Bearer': []}],
        tags=['Concepts'],
        summary='Concepts',
        description=(
            # '>Concepts endpoint displays a list of biomedical and other concepts contained in the user query.\n>\n'
            "The Concept endpoint maps user queries to formal biomedical and clinical concepts found in various biomedical vocabularies and ontologies. Each concept is identified by its UMLS identifier (CUI) and semantic type identifier (TUIs). Examples of semantic types include conditions, procedures and drugs.\n\n"
            "The main objective of this endpoint is to provide users with a means of refining their queries for searching other endpoints. For instance, a user who wants to search for articles on the Scholar API may start with a query in natural language and receive a list of relevant concepts ranked by similarity to the query. The user then selects the most specific concepts from the list and uses them to search the Scholar API instead of the original, less specific query.\n\n"
            "Users can conduct searches using either a single concept or multiple concepts through our elastic search. They can input multiple concepts by either entering all the concepts in a single query or separating each concept with a semicolon (“;”) for a more precise search.\n\n"
            "An example of this would be a user who is interested in the role of the SCN8a gene in epilepsy and inputs the query “SCN8a”. The search returns a list of concepts, from which the user selects the most relevant, such as “SCN8A-related epilepsy with encephalopathy,” “SCN8A gene,” and “SCN8A protein, human.” The user then uses these three more specific concepts to search on Scholar.\n\n"
            # '> The endpoint allows you to build new applications to discover relevant concepts in natural text. Query strings are mapped to UMLS concepts (CUIs), and for each concept, we also show its semantic type (TUI), which is the code that represents the category to which the concept belongs (e.g., conditions, procedures etc.).\n\n'
            # 'Using our elastic search, a user can search either a single query or a combination of queries. There are two ways that a user can search a combination of queries: (1) a user can simply link all queries into a single string; (2) for a more precise search, a user can separate multiple queries with “AND” operators, by simply adding a semicolon (“;”) between them.\n\n'
            # '__Example use-case:__ Display a list of concepts contained in a query.\n\n'
            # 'For example, a user interested in finding research articles on lung cancer and immunotherapy can query “lung cancer immunotherapy” at Research Articles endpoint. The user can use Concepts endpoint to get the list of all UMLS concepts onto which this specific query maps (since UMLS concepts contained in the query are used to search through articles).\n\n'
        ),
    )
    @use_kwargs(parser_cui.params, location='query')
    @cui_ns.response(404, 'No concept found.')
    @custom_marshal_with(ConceptsDataSchema)
    @jwt_required()
    @api.doc(parser=parser_cui)
    def get(self, **kwargs):
        """
        Search for Concepts

        :return: A list of concepts.
        """
        # Parse arguments
        args = parser_cui.parse_args()
        query = args.get('query')
        
        # Call the search_cui method
        return {"items": QUERY_CUI.search_cui(query)}


# Define namespace for Authors
author_ns = Namespace(
    'Authors',
    description='Endpoints for searching for authors',
    path='/author',
)

# Initialize parser for Author search
parser_author = SpecParser()
parser_author.add_argument('first_name', location='args', required=False, help='String input of a full first name', default="")
parser_author.add_argument('last_name', location='args', required=False, help='String input of a full last name', default="")
parser_author.add_argument('first_initial', location='args', required=False, help='String input of a initial first name', default="")
parser_author.add_argument('middle_initial', location='args', required=False, help='String input of a initial middle name', default="")
parser_author.add_argument('last_initial', location='args', required=False, help='String input of a initial last name', default="")
parser_author.add_argument('npi', location='args', required=False, help='String input of a npi', default="")

@author_ns.route('/', strict_slashes=False)
@author_ns.doc(security='Bearer')
class SearchAuthors(Resource, MethodResource):
    """
    Controller for the Authors endpoints.
    """
    @doc(
        security=[{'Bearer': []}],
        tags=['Concepts'],
        summary='Concepts',
        description=(
            # '>Concepts endpoint displays a list of biomedical and other concepts contained in the user query.\n>\n'
            "The Author endpoint maps user author names to articles\n\n"
            # '> The endpoint allows you to build new applications to discover relevant concepts in natural text. Query strings are mapped to UMLS concepts (CUIs), and for each concept, we also show its semantic type (TUI), which is the code that represents the category to which the concept belongs (e.g., conditions, procedures etc.).\n\n'
            # 'Using our elastic search, a user can search either a single query or a combination of queries. There are two ways that a user can search a combination of queries: (1) a user can simply link all queries into a single string; (2) for a more precise search, a user can separate multiple queries with “AND” operators, by simply adding a semicolon (“;”) between them.\n\n'
            # '__Example use-case:__ Display a list of concepts contained in a query.\n\n'
            # 'For example, a user interested in finding research articles on lung cancer and immunotherapy can query “lung cancer immunotherapy” at Research Articles endpoint. The user can use Concepts endpoint to get the list of all UMLS concepts onto which this specific query maps (since UMLS concepts contained in the query are used to search through articles).\n\n'
        ),
    )
    @use_kwargs(parser_author.params, location='query')
    @author_ns.response(404, 'No concept found.')
    # @custom_marshal_with(ConceptsDataSchema)
    @jwt_required()
    @api.doc(parser=parser_author)
    def get(self, **kwargs):
        """
        Search for Concepts

        :return: A list of concepts.
        """
        # Parse arguments
        args = parser_author.parse_args()
        page = args.get('page')
        size = args.get('size')
        # Get query parameters and normalize to uppercase
        first_name = args.get('first_name').upper()
        last_name = args.get('last_name').upper()
        first_initial = args.get('first_initial').upper()
        middle_initial = args.get('middle_initial').upper()
        last_initial = args.get('last_initial').upper()
        npi = args.get('npi').upper()
        
        # Search for authors matching the criteria
        return {"items": QUERY_CUI.search_by_authors(1, 10, first_name, last_name, first_initial, middle_initial, last_initial, npi)}

# Define namespace for Experts
experts_ns = Namespace(
    'New Experts',
    description='Endpoints for searching for experts',
    path='/new_expert',
)

# Initialize parser for Expert search
parser_expert = SpecParser()
parser_expert.add_argument('query', location='args', required=True,
                        help='Elastic search using a string input and returning a list of relevant experts. The input string can consist of one or multiple concepts, which can optionally be separated by a semicolon for a more precise search.')
# Scoring parameters
parser_expert.add_argument('title_boost', location='args', required=False, default=2000, type=int,
                    help='Weight boost for matches in the title')
parser_expert.add_argument('author_boost', location='args', required=False, default=1000, type=int,
                    help='Weight boost for matches in author names')
parser_expert.add_argument('phrase_boost', location='args', required=False, default=200, type=int,
                    help='Weight boost for exact phrase matches')
parser_expert.add_argument('max_word_weight', location='args', required=False, default=100, type=int,
                    help='Maximum weight assigned to a single word')
parser_expert.add_argument('cui_boost', location='args', required=False, default=1, type=int,
                    help='Weight boost for Concept Unique Identifier (CUI) matches')
parser_expert.add_argument('abstract_weight', location='args', required=False, default=0.5, type=float,
                    help='Weight for matches in the abstract')
parser_expert.add_argument('keyword_weight', location='args', required=False, default=0.75, type=float,
                    help='Weight for matches in keywords')
# Filters/Flags for specific procedure types
parser_expert.add_argument('laboratory_procedure', location='args', required=False, default=False, type=inputs.boolean,
                    help='Filter for laboratory procedures')
parser_expert.add_argument('therapeutic_procedure', location='args', required=False, default=False, type=inputs.boolean,
                    help='Filter for therapeutic procedures')
parser_expert.add_argument('diagnostic_procedure', location='args', required=False, default=False, type=inputs.boolean,
                    help='Filter for diagnostic procedures')
# Filters for publication year and h-index
parser_expert.add_argument('number_of_years', location='args', required=False, default=23, type=int,
                    help='Number of recent years to include')
parser_expert.add_argument('hlowest', location='args', required=False, default=0, type=int,
                    help='Minimum h-index filter')
parser_expert.add_argument('hhighest', location='args', required=False, default=1200, type=int,
                    help='Maximum h-index filter')

@experts_ns.route('/', strict_slashes=False)
@experts_ns.doc(security='Bearer')
class SearchExpert(Resource, MethodResource):
    """
    Controller for the expert endpoints.
    """
    @doc(
        security=[{'Bearer': []}],
        tags=['Expert'],
        summary='Expert',
        description=(
            'The Expert endpoint presents a list of authors of research articles that are relevant to the keywords or topics that the user inputs. This endpoint enables the creation of a biomedical expert search platform. Our database of research articles is refreshed daily to ensure the most current information is available.\n\n'
            "Our algorithms for author name disambiguation group articles that belong to the same author. The authors are sorted by the number of relevant articles. In addition, our algorithms for matching author identities with identities of healthcare professionals in the US allow us to link a unique NPI identifier for each such author.\n\n"
            "Our elastic search allows users to search using one or multiple concepts. There are two methods for searching using multiple concepts: (1) by entering all the concepts in a single query, or (2) for a more specific search, separating each concept with a semicolon (“;”).\n\n"
            "For instance, the endpoint can be used to display a list of experts in certain therapeutic areas, conditions, procedures, drugs, genes, or clinical study types. An example use-case would be a user who is interested in prostate cancer and immunotherapy and queries “prostate cancer; immunotherapy”.\n\n"
            # '>Research Articles endpoint displays a list of published articles related to the topics that a user is searching.\n>\n'
            # '>The endpoint allows you to build new applications to learn more about specific biomedical research. Our research article database is updated daily.\n\n'
            # 'Using our elastic search, a user can search either a single concept or a combination of concepts. There are two ways that a user can search a combination of concepts: (1) a user can simply link all concepts into a single query string; (2) for a more precise search, a user can separate multiple concepts with “AND” operators, by simply adding a semicolon (“;”) between them.\n\n'
            # '__Example use-case:__ Display a list of recent articles related to a given therapeutic area, condition, procedure, drug, gene or other biomedical concept.\n\n'
            # 'For example, a user interested in lung cancer and immunotherapy can query “lung cancer immunotherapy”. Alternatively, for a more precise search, a user can enter this query “lung cancer; immunotherapy”.\n\n'
        )
    )
    @use_kwargs(parser_expert.params, location='query')
    @experts_ns.response(404, 'No specialty found.')
    # @custom_marshal_with(NPIDataSchema)
    @jwt_required()
    @api.doc(parser=parser)
    def get(self, **kwargs):
        """
        Search for Experts

        :return: A list of experts.
        """
        # Parse arguments
        args = parser.parse_args()
        query = args.get('query')
        
        # Call search_authors from QUERY_CUI instance with all parameters
        return {"items": QUERY_CUI.search_authors(query,
                                                  args.get('laboratory_procedure'), args.get('therapeutic_procedure'), args.get('diagnostic_procedure'),
                                                args.get('number_of_years'), args.get('hlowest'), args.get('hhighest'),
                                                args.get('title_boost'), args.get('author_boost'), args.get('phrase_boost'), args.get('max_word_weight'), args.get('cui_boost'), args.get('abstract_weight'), args.get('keyword_weight'))}