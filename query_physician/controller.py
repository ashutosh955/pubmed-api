"""
API for specialties.
"""
import logging

# Flask extension imports
from flask_restx import Resource, Namespace
from flask_jwt_extended import jwt_required
from flask_apispec import doc, use_kwargs
from flask_apispec.views import MethodResource
from ...extensions import api
from ..shared.pagination import SpecParser

import os

# Import custom modules
from ...api.api_spec import custom_marshal_with
from .physician import QueryPhysician


logger = logging.getLogger(__name__)

# Initialize QueryPhysician with configuration file
QUERY_PHYSICIAN = QueryPhysician(os.path.dirname(__file__) + "/config.json")
