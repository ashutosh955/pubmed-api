from elasticsearch import Elasticsearch
from ..affiliation_parser.affiliation_parser import multiple_match_affil
import pandas as pd
import os
import re
from collections import Counter
from unidecode import unidecode

# Initialize Elasticsearch for NPI data
# Requires authentication credentials
es_npi = Elasticsearch(
    "xxxxxxx", http_auth=('xxxxx', 'xxxxx'))
npi_index = "npi-0.0.7" # npi index, which has the metadata of NPI registry, including name, location, taxonomy, etc. We use this to find the NPI number based on the name and affiliation information
taxonomy_index = "taxonomy-0.0.1" # taxonomy index, which has the mapping from department to taxonomy

# Initialize Elasticsearch for Semantic Scholar data
es_semantic = Elasticsearch(
    "xxxxxxx", http_auth=('xxxxx', 'xxxxx'))
s_index = "semantic-0.0.1" # semantic scholar index
a_index = "author-0.0.1" # author index in semantic scholar, which has more detailed author information than the one in semantic-0.0.1

# Load department to taxonomy mapping from CSV file
root_path = os.path.abspath(os.path.dirname(__file__))
df = pd.read_csv(root_path + '/dept_to_tax.csv')
df = df.fillna("")
list_department = []

# Process the department data into a list of dictionaries
for i, row in df.iterrows():
    # Tokenize extracted department keywords
    key_set = set(row['Extracted department key words'].lower().split())
    output = {}
    for key in df.columns:
        if key == 'Extracted department key words' or row[key] == '':
            continue
        output[key] = row[key]
    list_department.append([key_set, output])


def query_semantic_author(author_id):
    """query semantic author metadata from author_id"""
    # Search for author in semantic scholar author index
    author_result = es_semantic.search(index=a_index, body={
        "query": {
            "term": {
                "authorid": author_id
            }
        }
    })['hits']['hits']
    
    # Return source if found, else None
    if len(author_result) != 0:
        author_result = author_result[0]['_source']
    else:
        author_result = None
    return author_result


def get_first_name(last_name, pubmed_data, semantic_data):
    """get first name of the author
        1. get from pubmed data first
        2. if None see at aliases of semantic scholar
            2.1 check only ones that have the same lastname
            2.2 the first name needs to be full name (> 1 char and the last one is not ".")
            2.2 if there is more than one full first name return None
    """
    # Try getting first name from PubMed data
    first_name = pubmed_data['first_name']
    if first_name is not None:
        return first_name

    got_first = False
    # If not in PubMed, check semantic scholar aliases
    if semantic_data is not None and 'aliases' in semantic_data and semantic_data['aliases'] is not None:
        for alias in semantic_data['aliases']:
            alias = alias.upper()
            split = alias.split(" " + last_name)
            if len(split) == 1:
                continue
            # Check for valid first name in alias
            if len(split[0]) > 1 and len(split[0].split()) == 1 and split[0][-1] != ".":
                first_name = split[0]
                if got_first:
                    first_name = None # Clear if multiple valid first names found (ambiguous)
                    break
                got_first = True
    return first_name


def get_middle_name(first_name, last_name, pubmed_data, semantic_data):
    """Extract middle initial name and full middle name if exists
        1. Extract middle initial
        2. Extract middle name (full) in the aliases which have both first_name and last_name
            2.1 full middle name should have more than 1 char and . is not at the end
    """
    # Get middle initial from PubMed
    middle_initial = pubmed_data['middle_initial']
    if middle_initial is None:
        middle_initial = ""
    middle_name = ''
    
    # Try getting full middle name from semantic aliases
    if semantic_data is not None and 'aliases' in semantic_data and semantic_data['aliases'] is not None:
        for alias in semantic_data['aliases']:
            alias = alias.upper()
            split = alias.split(first_name + " ")
            if len(split) == 1:
                continue
            split = split[1].split(" " + last_name)
            if len(split) == 1:
                continue
            # Check for valid middle name
            if len(split[0]) > 1 and split[0][-1] != ".":
                middle_name = split[0]
    return middle_initial, middle_name


def build_npi_location(affiliations):
    """
    Build Elasticsearch query clauses for matching NPI locations based on affiliations.
    """
    location = []
    for af in affiliations:
        for a in af:
            # Extract city and state if available
            city = None
            if 'us_city' in a:
                city = a['us_city']
            state = None
            if 'us_state' in a:
                state = a['us_state']
            
            # Lists to hold query clauses
            must_list = []
            must_list_2 = []  # for abbreviation (salt lake city -> SLC)
            must_org_list = []
            must_org_list_2 = []  # for abbreviation (salt lake city -> SLC)
            
            if city:
                # Add city match clause
                must_list.append(
                    {
                        "term": {
                            "address.city.keyword": city
                        }
                    }
                )
                # Add city abbreviation match clause
                must_list_2.append(
                    {
                        "term": {
                            # first char of every word
                            "address.city.keyword": "".join([word[0] for word in city.split()]).upper()
                        }
                    }
                )
                # Add organization city match clause
                must_org_list.append(
                    {
                        "term": {
                            "organization.city.keyword": city
                        }
                    }
                )
                must_org_list_2.append(
                    {
                        "term": {
                            # first char of every word
                            "organization.city.keyword": "".join([word[0] for word in city.split()]).upper()
                        }
                    }
                )
                location.append({
                    "constant_score": {
                        "filter": {
                            "term": {
                                "address.city.keyword": city 
                            }
                        }
                    }
                })
                location.append({
                    "constant_score": {
                        "filter": {
                            "term": {
                                "organization.city.keyword": city 
                            }
                        }
                    }
                })
            
            if state:
                # Add state match clause
                must_list.append(
                    {
                        "term": {
                            "address.state.keyword": state
                        }
                    }
                )
                must_org_list.append(
                    {
                        "term": {
                            "organization.state.keyword": state
                        }
                    }
                )
                if must_list_2:
                    must_list_2.append(
                        {
                            "term": {
                                "address.state.keyword": state
                            }
                        }
                    )
                if must_org_list_2:
                    must_org_list_2.append(
                        {
                            "term": {
                                "address.state.keyword": state
                            }
                        }
                    )
            
            # Combine clauses into filter queries
            if must_list:
                location.append({
                    "constant_score": {
                        "filter": {
                            "bool": {
                                "must": must_list
                            }
                        }
                    }
                })
            if must_list_2:
                location.append(
                    {
                        "constant_score": {
                            "filter": {
                                "bool": {
                                    "must": must_list_2
                                }
                            }
                        }
                    })
            if must_org_list:
                location.append(
                    {
                        "constant_score": {
                            "filter": {
                                "bool": {
                                    "must": must_org_list
                                }
                            }
                        }
                    })
            if must_org_list_2:
                location.append(
                    {
                        "constant_score": {
                            "filter": {
                                "bool": {
                                    "must": must_org_list_2
                                }
                            }
                        }
                    })

            # Check for institution matches
            for institution in a['institution']:
                institution = institution.upper().strip().replace("'", "")
                if institution:
                    location.append(
                        {
                            "constant_score": {
                                "filter": {
                                    "multi_match": {
                                        "query":    institution,
                                        "fields": ["medical_school.keyword", "organization.organization_name.keyword", "hospital_affiliation.name.keyword"]
                                    }
                                },
                                "boost": 10
                            },
                        }
                    )
    return location


def extract_taxonomy(department):
    """
    Extract taxonomy information from department string.
    Matches department words against the pre-loaded department list.
    """
    input_set = set(department.lower().split())
    all_match = {
        "Grouping": set(),
        "Classification": set(),
        "Specialization": set(),
    }
    for key_set, output in list_department:
        # Check if all keywords in key_set are present in input_set
        if len(input_set.intersection(key_set)) == len(key_set):
            for key in output:
                all_match[key].add(output[key])
    return all_match


def get_taxonomy(department):
    """
    Get taxonomy from Elasticsearch based on department.
    """
    extracted = extract_taxonomy(department)
    should_list = []
    for key in extracted:
        search_key = key.lower() + '.keyword'
        for e in extracted[key]:
            should_list.append({
                "term": {
                    search_key: e
                }
            })
    # Search in taxonomy index
    result = es_npi.search(index=taxonomy_index, body={
        "size": 1000,
        "_source": ['taxonomy'],
        "query": {
            "bool": {
                "should": should_list,
                "minimum_should_match": 1
            }
        }
    })
    taxonomy_user = set([doc['_source']['taxonomy']
                        for doc in result['hits']['hits']])
    return taxonomy_user


def build_taxonomy(taxonomy_user):
    """
    Build Elasticsearch filter clauses for taxonomy matching.
    """
    condition = []
    for tax in taxonomy_user:
        condition.append({
            "constant_score": {
                "filter": {
                    "multi_match": {
                        "query":    tax,
                        "fields": ["taxonomy.taxonomy.keyword"]
                    }
                },
                "boost": 5
            },
        })
    return condition


def build_npi_query(all_parsed_name, affiliations, taxonomy_user):
    """
    Construct the full Elasticsearch query for NPI matching.
    Combines name matching (last, first, middle), location matching, and taxonomy matching.
    """
    condition = [
        {
            "constant_score": {
                "filter": {
                    "bool": {
                        "should": [
                            {
                                "multi_match": {
                                    "query":    last_name.strip().upper(),
                                    "fields": ["name.last_name.keyword"]
                                }
                            } for last_name in all_parsed_name['last_name']
                        ],
                        "minimum_should_match": 1
                    }
                },
                "boost": 50
            }
        },
    ]
    if len(all_parsed_name['first_name']):
        condition.append({
            "constant_score": {
                "filter": {
                    "bool": {
                        "should": [
                            {
                                "multi_match": {
                                    "query":    name.strip().upper(),
                                    "fields": ["name.first_name.keyword"]
                                }
                            } for name in all_parsed_name['first_name']
                        ],
                        "minimum_should_match": 1
                    }
                },
                "boost": 50
            },
        })
    if len(all_parsed_name['middle_name']):
        condition.append({
            "constant_score": {
                "filter": {
                    "bool": {
                        "should": [
                            {
                                "multi_match": {
                                    "query":    name.strip().upper(),
                                    "fields": ["name.middle_name.keyword"]
                                }
                            } for name in all_parsed_name['middle_name']
                        ],
                        "minimum_should_match": 1
                    }
                },
                "boost": 4
            },
        })
    if len(all_parsed_name['middle_initial']):
        condition.append({
            "constant_score": {
                "filter": {
                    "bool": {
                        "should": [
                            {
                                "prefix": {
                                    "name.middle_name.keyword": initial.strip().upper()
                                }
                            } for initial in all_parsed_name['middle_initial']
                        ],
                        "minimum_should_match": 1
                    }
                },
                "boost": 4
            },
        })
    # Add location-based conditions from affiliations
    condition.append(
        {
            "bool": {
                "should": build_npi_location(affiliations),
                "minimum_should_match": 1
            }
        }
    )
    # Add taxonomy-based conditions
    condition += build_taxonomy(taxonomy_user)
    return condition


def get_affiliation(pubmed_data, semantic_data):
    """
    Extract and process affiliation strings from PubMed and Semantic Scholar data.
    """
    affiliations = [multiple_match_affil(af)
                    for af in pubmed_data['affiliations']]
    if semantic_data is not None and 'affiliations' in semantic_data and semantic_data['affiliations'] is not None:
        for af in semantic_data['affiliations']:
            affiliations.append(multiple_match_affil(af))
    return affiliations


def check_american(affiliations):
    """
    Check if the affiliations are located in the United States.
    Determines if NPI search is relevant.
    """
    is_american = True
    for af in affiliations:
        for a in af:
            if a['country'] != "" and a['country'] != "united states of america":
                is_american = False
    return is_american


def request_npi(conditions):
    """
    Execute the NPI search query in Elasticsearch.
    """
    result = es_npi.search(index=npi_index, body={
        "size": 10,
        "query": {
            "bool": {
                "must": conditions[:2],
                "should": conditions[2:]
            }
        },
        "min_score": 102
    })
    return result['hits']['hits']


def get_all_alias(pubmed_data, author_result):
    """
    Analyze all available name aliases to gather statistics on name parts.
    Counts occurrences of first names, last names, initials, etc. to find the most common forms.
    """
    stat = {
        'first_name': Counter(),
        'first_initial': Counter(),
        'middle_name': Counter(),
        'middle_initial': Counter(),
        'last_name': Counter(),
        'suffix': Counter()
    }
    if pubmed_data['first_name']:
        stat['first_name'][pubmed_data['first_name']] += 1
    if pubmed_data['middle_initial']:
        stat['middle_initial'][pubmed_data['middle_initial']] += 1
    stat['last_name'][pubmed_data['last_name']] += 1
    if author_result is None:
        return stat
    name = [author_result['name']]
    if author_result is not None and 'aliases' in author_result and author_result['aliases'] is not None:
        for alias in author_result['aliases']:
            name.append(unidecode(alias))
    unique = set()
    for n in name:
        all_name = []
        for an in n.split():
            all_name += an.split('.')
        all_name = list(filter(lambda x: x != "", all_name))
        unique.add(" ".join(all_name))
    for un in unique:
        names = un.split()
        first_index = 0
        last_index = -1
        while is_suffix(names[last_index]):
            stat['suffix'][name[last_index]] += 1
            last_index -= 1
        stat['last_name'][names[last_index].upper()] += 1
        if is_initial(names[first_index]):
            stat['first_initial'][names[first_index].upper()] += 1
        else:
            stat['first_name'][names[first_index].upper()] += 1
        initial_count = 0
        for m in names[first_index+1:last_index]:
            if is_initial(m):
                stat['middle_initial'][m.upper()] += 1
                initial_count += 1
            else:
                stat['middle_name'][m.upper()] += 1
        middle_number = len(names[first_index+1:last_index])
        if middle_number > 1:
            if middle_number == initial_count:
                stat['middle_name']["".join(
                    names[first_index+1:last_index]).upper()] += 1
            stat['middle_name'][" ".join(
                names[first_index+1:last_index]).upper()] += 1
    return stat


def is_initial(name):
    return re.match(r'^[A-Z]+$', name)


def is_suffix(name):
    suffix = ['jr', 'sr', 'ii', 'iii', 'iv', 'v', '2nd', '3rd']
    name = name.lower()
    return name in suffix


def get_best_name(all_parsed_name):
    """
    Determine the most likely first, middle, and last name from the aggregated name statistics.
    Prioritizes full names over initials.
    """
    first_name = ""
    # Try to get most common full first name, then fall back to initial
    if len(all_parsed_name['first_name']) >= 1:
        first_name, _ = all_parsed_name['first_name'].most_common(1)[0]
    elif len(all_parsed_name['first_initial']) >= 1:
        first_name, _ = all_parsed_name['first_initial'].most_common(1)[0]

    middle_name = ""
    # Try to get most common full middle name, then fall back to initial
    if len(all_parsed_name['middle_name']) >= 1:
        middle_name, _ = all_parsed_name['middle_name'].most_common(1)[0]
    elif len(all_parsed_name['middle_initial']) >= 1:
        middle_name, _ = all_parsed_name['middle_initial'].most_common(1)[0]

    last_name, _ = all_parsed_name['last_name'].most_common(1)[0]
    return first_name, middle_name, last_name


def get_npi(pubmed_data, semantic_id, verbose=False, complete_data=False):
    """
    Main function to retrieve NPI (National Provider Identifier) data for a given author.
    
    Processing Steps:
    1. Query Semantic Scholar for author metadata.
    2. Analyze name aliases to determine best name.
    3. Extract affiliations and taxonomy/specialty.
    4. Verify if author is associated with US institutions.
    5. Construct and execute NPI query against Elasticsearch.
    6. Return matched NPI data or structured empty result.
    
    :param pubmed_data: Dictionary containing pubmed article metadata.
    :param semantic_id: Semantic Scholar author ID.
    :param verbose: Print debug info.
    :param complete_data: Whether to include full address and department info in result.
    """
    # 1. Query Semantic Scholar
    if semantic_id is None:
        author_result = None
    else:
        author_result = query_semantic_author(semantic_id)

    # if verbose:
    #     print(author_result)

    # 2-3. Preprocess names and affiliations
    all_parsed_name = get_all_alias(pubmed_data, author_result)
    first_name, middle_name, last_name = get_best_name(all_parsed_name)
    affiliations = get_affiliation(pubmed_data, author_result)
    
    # 3. Build taxonomy set from affiliations
    taxonomy_user = set()
    for af in affiliations:
        for each_af in af:
            for d in each_af['department']:
                tu = get_taxonomy(d)
                taxonomy_user = taxonomy_user.union(tu)

    author_id = ""
    if author_result is not None and 'authorid' in author_result:
        author_id = author_result['authorid']
    return_object = {
        'author': author_id,
        'npi': '',
        'parsed_name': {'first_name': first_name, 'middle_name': middle_name, 'last_name': last_name},
    }
    if len(affiliations) == 0:
        return return_object

    # 4. Check if american
    if not check_american(affiliations):
        if verbose:
            print("No result: not american")
        return return_object

    # 5. Request NPI data
    condition = build_npi_query(all_parsed_name, affiliations, taxonomy_user)
    result = request_npi(condition)

    # 6. Format and return results
    if complete_data:
        converted_affil = []
        converted_organization = []
        converted_department = set()
        for af in affiliations:
            for each_af in af:
                if each_af['us_state'] != "" or each_af['us_state'] != "":
                    converted_affil.append({
                        'country_code': each_af['country'],
                        'state': each_af['us_state'],
                        'city': each_af['us_city']
                    })
                for ins in each_af['institution']:
                    if ins != "" or each_af['us_state'] != "" or each_af['us_state'] != "":
                        converted_organization.append({
                            'organization_name': ins,
                            'state': each_af['us_state'],
                            'city': each_af['us_city'],
                        })
                for dep in each_af['department']:
                    converted_department.add(dep)
        return_object['address'] = converted_affil
        return_object['organization'] = converted_organization
        return_object['department'] = list(converted_department)
    if len(result) == 0:
        if verbose:
            print("No result")
        return return_object
    else:
        max_score = result[0]['_score']
        if len(result) > 1 and max_score == result[1]:
            if verbose:
                print("Many results")
            return return_object
        if verbose:
            for doc in result:
                print(doc)
        return_object['npi'] = result[0]['_source']['npi']
        if complete_data:
            del return_object['address']
            del return_object['organization']
            for key in result[0]['_source']:
                if key not in set(['npi', 'name', 'entity_type']):
                    return_object[key] = result[0]['_source'][key]
        return return_object


def get_npi_data(pmid, pubmed_article, verbose=False, complete_data=False):
    semantic_result = es_semantic.search(index=s_index, body={
        "query": {
            "term": {
                "externalids.PubMed": pmid
            }
        }
    })
    authors = pubmed_article['authors']
    if len(semantic_result['hits']['hits']) == 0:
        s_authors = [None for _ in authors]
    else:
        semantic = semantic_result['hits']['hits'][0]['_source']
        s_authors = semantic['authors']
    # Combine author
    npis = []
    for ap, ase in zip(authors, s_authors):
        aid = None
        if ase is not None:
            aid = ase['authorId']
        npi = get_npi(ap, aid, verbose, complete_data)
        npis.append(npi)
        if verbose:
            print()
    return npis
