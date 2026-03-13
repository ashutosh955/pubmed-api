from elasticsearch import Elasticsearch
import json
from typing import Dict, List

# Mapping from grouping code to descriptive name
GROUPING_MAPS = {
    "1": "Allopathic & Osteopathic Physicians",
    "2": "Behavioral Health & Social Service Providers",
    "3": "Chiropractic Providers",
    "4": "Dental Providers",
    "5": "Dietary & Nutritional Service Providers",
    "6": "Emergency Medical Service Providers",
    "7": "Eye and Vision Services Providers",
    "8": "Nursing Service Providers",
    "9": "Nursing Service Related Providers",
    "10": "Other Service Providers",
    "11": "Pharmacy Service Providers",
    "12": "Physician Assistants & Advanced Practice Nursing Providers",
    "13": "Podiatric Medicine & Surgery Service Providers",
    "14": "Respiratory, Developmental, Rehabilitative and Restorative Service Providers",
    "15": "Speech, Language and Hearing Service Providers",
    "16": "Student, Health Care",
    "17": "Technologists, Technicians & Other Technical Service Providers",
    "18": "Agencies",
    "19": "Ambulatory Health Care Facilities",
    "20": "Hospital Units",
    "21": "Hospitals",
    "22": "Laboratories",
    "23": "Managed Care Organizations",
    "24": "Nursing & Custodial Care Facilities",
    "25": "Residential Treatment Facilities",
    "26": "Respite Care Facility",
    "27": "Suppliers",
    "28": "Transportation Services",
    "29": "Group"
}


class QueryPhysician:

    def __init__(self, config_file: str):
        """
        Initialize QueryPhysician with configuration.
        """
        with open(config_file) as f:
            config = json.load(f)
        self.es = Elasticsearch(config['es_server'], http_auth=(
            config['es_user'], config['es_password']))
        self.npi_index = config['npi_index']
        self.hospital_index = config['hospital_index']
        self.taxonomy_index = config['taxonomy_index']

    def get_hospital_ids(self, hospital_id: str, hospital_names: str):
        """
        Get hospital IDs based on provided ID list and/or hospital names.
        Searches the hospital index for name matches.
        """
        hospital_ids = []
        # Process explicit hospital IDs
        for h in hospital_id.split(";"):
            h = h.strip()
            if h != "":
                hospital_ids.append((h, 1000))
        
        # Search for hospitals by name
        for hl in hospital_names.split(";"):
            hl = hl.strip()
            if hl == "":
                continue
            hl = hl.upper()
            result = self.es.search(index=self.hospital_index, body={
                "size": 10,
                "query": {
                    "bool": {
                        "should": [
                            {
                                "match": {
                                    "name.keyword": {
                                        "query": hl,
                                        "boost": 100
                                    }
                                }
                            },
                            {
                                "match_phrase": {
                                    "name": {
                                        "query": hl,
                                        "boost": 50
                                    }
                                }
                            },
                            {
                                "match": {
                                    "name": hl
                                }
                            }
                        ],
                        "minimum_should_match": 1
                    }
                }
            })
            for i in result['hits']['hits']:
                hospital_ids.append((i['_id'], i['_score']))
        return hospital_ids

    def query_taxonomy(self, taxonomy_id: str, grouping: str, description: str):
        """
        Query the taxonomy index based on IDs, grouping, or description.
        Constructs a boolean query with boost factors.
        """
        # taxonomy ids
        all_should = []
        must_list_id = []
        for n in taxonomy_id.split(";"):
            n = n.strip()
            if n == "":
                continue
            must_list_id += [
                {
                    "match": {
                        "taxonomy.keyword": {
                            "query": n,
                            "boost": 10000
                        }
                    }
                }
            ]
        if must_list_id:
            all_should.append(
                {
                    "bool": {
                        "must": must_list_id
                    }
                })

        should_list = []
        must_list_keyword = []
        for n in grouping.split(";"):
            n = n.strip()
            if n == "":
                continue
            must_list_keyword += [
                {
                    "multi_match": {
                        "type":  "phrase",
                        "query":    n,
                        "fields":   ["grouping^500"]
                    }
                }
            ]
            should_list += [
                {
                    "multi_match": {
                        "query":    n,
                        "fields":   ['grouping.keyword^1000']
                    }
                }
            ]

        if len(must_list_keyword) != 0:
            all_should.append({
                "bool": {
                    "must": must_list_keyword,
                    "should": should_list,
                }
            })

        should_list = []
        must_list_keyword = []
        for n in description.split(";"):
            n = n.strip()
            if n == "":
                continue
            must_list_keyword += [
                {
                    "multi_match": {
                        "type":  "phrase",
                        "query":    n,
                        "fields":   ["specialization^500", "classification^500"]
                    }
                }
            ]
            should_list += [
                {
                    "multi_match": {
                        "query":    n,
                        "fields":   ["specialization.keyword^1000", "classification.keyword^1000"]
                    }
                }
            ]
        if len(must_list_keyword) != 0:
            all_should.append({
                "bool": {
                    "must": must_list_keyword,
                    "should": should_list,
                }
            })

        result = self.es.search(index=self.taxonomy_index, body={
            "size": 100,
            "query": {
                "bool": {
                    "should": all_should,
                    "minimum_should_match": 1
                }
            }
        })

        return result, all_should

    def get_taxonomy_ids(self, taxonomy_id: str, grouping: str, description: str):
        """
        Get taxonomy IDs from description fields.
        Wrapper around query_taxonomy to extract just the IDs and scores.
        """
        result, should = self.query_taxonomy(
            taxonomy_id, grouping, description)
        taxonomy_ids = []
        if len(should) != 0:
            for i in result['hits']['hits']:
                taxonomy_ids.append((i['_id'], i['_score']))
        return taxonomy_ids

    def get_physician(self, query: Dict[str, str]):
        """
        Search for physicians (NPI records) based on a dictionary of criteria.
        Constructs a complex boolean query matching various fields like name, location, 
        taxonomy, hospital affiliation etc.
        """
        entity_type = query.get("entity_type", "")
        first_name = query.get("first_name", "")
        last_name = query.get("last_name", "")
        gender = query.get("gender", "")
        city = query.get("city", "")
        state = query.get("state", "")
        zip_code = query.get("zip_code", "")
        npis = query.get("npis", "")
        organization_name = query.get("organization_name", "")
        grouping = query.get("taxonomy_grouping", "")
        specialty = query.get("taxonomy_classification/specialization", "")
        taxonomy_id = query.get("taxonomy_ids", "")
        hospital_lbn = query.get("hospital_name", "")
        hospital_ccn = query.get("hospital_id", "")

        entity_type = entity_type if entity_type is not None else ""
        first_name = first_name if first_name is not None else ""
        last_name = last_name if last_name is not None else ""
        gender = gender if gender is not None else ""
        city = city if city is not None else ""
        state = state if state is not None else ""
        zip_code = zip_code if zip_code is not None else ""
        npis = npis if npis is not None else ""
        organization_name = organization_name if organization_name is not None else ""
        grouping = grouping if grouping is not None else ""
        specialty = specialty if specialty is not None else ""
        taxonomy_id = taxonomy_id if taxonomy_id is not None else ""
        hospital_lbn = hospital_lbn if hospital_lbn is not None else ""
        hospital_ccn = hospital_ccn if hospital_ccn is not None else ""

        if grouping in GROUPING_MAPS:
            grouping = GROUPING_MAPS[grouping]
        else:
            grouping = ""

        # Hospital ids
        taxonomy_ids = self.get_taxonomy_ids(taxonomy_id, grouping, specialty)
        hospital_ids = self.get_hospital_ids(hospital_ccn, hospital_lbn)
        must_list = []
        should_list = []
        # Match NPIs if provided
        for n in npis.split(";"):
            n = n.strip()
            if n == "":
                continue
            n = int(n)
            should_list += [
                {
                    "match": {
                        "npi": {
                            "query": n,
                            "boost": 1000
                        }
                    }
                }
            ]
        if len(should_list) != 0:
            must_list.append({
                "bool": {
                    "should": should_list,
                    "minimum_should_match": 1
                }
            })

        if entity_type != "":
            must_list += [
                {
                    "term": {
                        "entity_type": entity_type,
                    }
                },
            ]

        if gender != "":
            must_list += [
                {
                    "term": {
                        "gender.keyword": gender.strip().upper()
                    }
                }
            ]

        if first_name != "":
            must_list += [
                {
                    "multi_match": {
                        "query":    first_name.strip().upper(),
                        "fields": ["name.first_name.keyword^1000"]
                    }
                },
            ]

        if last_name != "":
            must_list += [
                {
                    "multi_match": {
                        "query":    last_name.strip().upper(),
                        "fields": ["name.last_name.keyword^1000"]
                    }
                },
            ]

        should_list = []
        for n in city.split(";"):
            n = n.strip()
            if n == "":
                continue
            should_list += [
                {
                    "multi_match": {
                        "query":    n.upper(),
                        "fields":   ["address.city.keyword^1000", "organization.city.keyword^500"]
                    }
                },
                {
                    "multi_match": {
                        "type":     "phrase",
                        "query":    n.upper(),
                        "fields":   ["address.city^500", "organization.city^250"]
                    }
                },
            ]
        if len(should_list) != 0:
            must_list.append({
                "bool": {
                    "should": should_list,
                    "minimum_should_match": 1
                }
            })

        should_list = []
        for n in state.split(";"):
            n = n.strip()
            if n == "":
                continue
            should_list += [
                {
                    "multi_match": {
                        "query":    n.upper(),
                        "fields":   ["address.state.keyword^1000", "organization.state.keyword^500"]
                    }
                },
                {
                    "multi_match": {
                        "type":     "phrase",
                        "query":    n.upper(),
                        "fields":   ["address.state^500", "organization.state^250"]
                    }
                },
            ]
        if len(should_list) != 0:
            must_list.append({
                "bool": {
                    "should": should_list,
                    "minimum_should_match": 1
                }
            })

        should_list = []
        for n in zip_code.split(";"):
            n = n.strip()
            if n == "":
                continue
            should_list += [
                {
                    "multi_match": {
                        "query":    n.upper(),
                        "fields":   ["address.zip_code.keyword^1000", "organization.zip_code.keyword^500"]
                    }
                },
                {
                    "multi_match": {
                        "type":     "phrase",
                        "query":    n.upper(),
                        "fields":   ["address.zip_code^500", "organization.zip_code^250"]
                    }
                },
            ]
        if len(should_list) != 0:
            must_list.append({
                "bool": {
                    "should": should_list,
                    "minimum_should_match": 1
                }
            })

        should_list = []
        for n in organization_name.split(";"):
            n = n.strip()
            if n == "":
                continue
            should_list += [
                {
                    "multi_match": {
                        "query":    n.upper(),
                        "fields":   ["organization.organization_name.keyword^1000", "name.organization.keyword^1000", "organization.organization_name", "name.organization"]
                    }
                },
                {
                    "multi_match": {
                        "type":     "phrase",
                        "query":    n.upper(),
                        "fields":   ["organization.organization_name^500", "name.organization^500"]
                    }
                },
            ]
        if len(should_list) != 0:
            must_list.append({
                "bool": {
                    "should": should_list,
                    "minimum_should_match": 1
                }
            })

        should_list = []
        for h, s in hospital_ids:
            should_list += [
                {
                    "match": {
                        "hospital_affiliation.keyword": {
                            "query": h,
                            "boost": s
                        }
                    }
                }
            ]
        if len(should_list) != 0:
            must_list.append({
                "bool": {
                    "should": should_list,
                    "minimum_should_match": 1
                }
            })

        should_list = []
        for h, s in taxonomy_ids:
            should_list += [
                {
                    "match": {
                        "taxonomy.taxonomy.keyword": {
                            "query": h,
                            "boost": s
                        }
                    }
                }
            ]
        if len(should_list) != 0:
            must_list.append({
                "bool": {
                    "should": should_list,
                    "minimum_should_match": 1
                }
            })

        result = self.es.search(index=self.npi_index, body={
            "size": 10,
            "query": {
                "bool": {
                    "must": must_list,
                }
            }
        })
        taxonomy_result = set()
        for i in result['hits']['hits']:
            for s in i['_source']['taxonomy']:
                taxonomy_result.add(s['taxonomy'])
        t_data = self.get_taxonomy_data(list(taxonomy_result))

        hosptial_result = set()
        for i in result['hits']['hits']:
            if 'hospital_affiliation' in i['_source']:
                for s in i['_source']['hospital_affiliation']:
                    s = s['id']
                    if isinstance(s, float):
                        s = int(s)
                    if isinstance(s, int):
                        s = str(s)
                    hosptial_result.add(s)
        h_data = self.get_hospital_data(list(hosptial_result))

        output = []
        for i in result['hits']['hits']:
            i = i['_source']
            score = []
            for s in i['taxonomy']:
                for k in t_data[s['taxonomy']]:
                    s[k] = t_data[s['taxonomy']][k]
            if 'hospital_affiliation' in i:
                hospital_affiliation = []
                for s in i['hospital_affiliation']:
                    s = s['id']
                    if isinstance(s, float):
                        s = int(s)
                    if isinstance(s, int):
                        s = str(s)
                    if s not in h_data:
                        continue
                    hos = h_data[s]
                    hospital_affiliation.append(hos)
                    score.append(hos['combined_score'])
                i['hospital_affiliation'] = hospital_affiliation
            else:
                i['hospital_affiliation'] = []
            if len(score) > 0:
                score = sum(score) / len(score)
            else:
                score = 0
            mips = i['final_MIPS_score']
            if mips == "":
                mips = 0
            i['quality_scores'] = {
                "final_MIPS_score": mips,
                "overall_hospital_scores": score
            }
            del i['final_MIPS_score']
            output.append(i)

        return output

    def get_taxonomy_data(self, taxonomy_id: List[str]):
        """
        Retrieve full taxonomy data for a list of taxonomy IDs.
        """
        taxonomy_data = {}
        result = self.es.search(index=self.taxonomy_index, body={
            "size": len(taxonomy_id),
            "query": {
                "terms": {
                    "_id": taxonomy_id
                }
            }
        })
        for i in result['hits']['hits']:
            taxonomy_data[i['_id']] = i['_source']
        return taxonomy_data

    def get_hospital_data(self, hospital_ids: List[str]):
        """
        Retrieve full hospital data for a list of hospital IDs.
        """
        hospital_data = {}
        result = self.es.search(index=self.hospital_index, body={
            "size": len(hospital_ids),
            "query": {
                "terms": {
                    "_id": hospital_ids
                }
            }
        })
        for i in result['hits']['hits']:
            hospital_data[i['_id']] = i['_source']
        return hospital_data

    def get_hospital(self, query: Dict[str, str]):
        """
        Search for hospitals based on multiple criteria (name, type, location).
        """
        hospital_name = query.get("hospital_name", "")
        hospital_type = query.get("hospital_type", "")
        hospital_id = query.get("hospital_id", "")
        city = query.get("city", "")
        state = query.get("state", "")
        zip_code = query.get("zip_code", "")

        hospital_name = hospital_name if hospital_name is not None else ""
        hospital_id = hospital_id if hospital_id is not None else ""
        hospital_type = hospital_type if hospital_type is not None else ""
        city = city if city is not None else ""
        state = state if state is not None else ""
        zip_code = zip_code if zip_code is not None else ""

        must_list = []
        should_list = []
        for n in hospital_id.split(";"):
            n = n.strip()
            if n == "":
                continue
            should_list += [
                {
                    "match": {
                        "id.keyword": {
                            "query": n,
                            "boost": 10000
                        }
                    }
                }
            ]

        if len(should_list) != 0:
            must_list.append({
                "bool": {
                    "should": should_list,
                    "minimum_should_match": 1
                }
            })

        should_list = []
        for n in hospital_name.split(";"):
            n = n.strip()
            if n == "":
                continue
            should_list += [
                {
                    "multi_match": {
                        "query":    n.upper(),
                        "fields":   ['name.keyword^1000']
                    }
                },
                {
                    "multi_match": {
                        "type":     "phrase",
                        "query":    n.upper(),
                        "fields":   ["name^500"]
                    }
                },
            ]

        if len(should_list) != 0:
            must_list.append({
                "bool": {
                    "should": should_list,
                    "minimum_should_match": 1
                }
            })

        should_list = []
        for n in hospital_type.split(";"):
            n = n.strip()
            if n == "":
                continue
            should_list += [
                {
                    "multi_match": {
                        "query":    n.upper(),
                        "fields":   ['hospital_type.keyword^1000']
                    }
                },
                {
                    "multi_match": {
                        "type":     "phrase",
                        "query":    n.upper(),
                        "fields":   ["hospital_type^500"]
                    }
                },
            ]

        if len(should_list) != 0:
            must_list.append({
                "bool": {
                    "should": should_list,
                    "minimum_should_match": 1
                }
            })

        should_list = []
        for n in state.split(";"):
            n = n.strip()
            if n == "":
                continue
            should_list += [
                {
                    "multi_match": {
                        "query":    n.upper(),
                        "fields":   ["state.keyword^1000"]
                    }
                },
                {
                    "multi_match": {
                        "type":     "phrase",
                        "query":    n.upper(),
                        "fields":   ["state^500"]
                    }
                },
            ]

        if len(should_list) != 0:
            must_list.append({
                "bool": {
                    "should": should_list,
                    "minimum_should_match": 1
                }
            })

        should_list = []
        for n in zip_code.split(";"):
            n = n.strip()
            if n == "":
                continue
            should_list += [
                {
                    "multi_match": {
                        "query":    n.upper(),
                        "fields":   ["zip_code.keyword^1000"]
                    }
                },
                {
                    "multi_match": {
                        "type":     "phrase",
                        "query":    n.upper(),
                        "fields":   ["zip_code^500"]
                    }
                },
            ]

        if len(should_list) != 0:
            must_list.append({
                "bool": {
                    "should": should_list,
                    "minimum_should_match": 1
                }
            })

        should_list = []
        for n in city.split(";"):
            n = n.strip()
            if n == "":
                continue
            should_list += [
                {
                    "multi_match": {
                        "query":    n.upper(),
                        "fields":   ["city.keyword^1000"]
                    }
                },
                {
                    "multi_match": {
                        "type":     "phrase",
                        "query":    n.upper(),
                        "fields":   ["city^500"]
                    }
                },
            ]

        if len(should_list) != 0:
            must_list.append({
                "bool": {
                    "should": should_list,
                    "minimum_should_match": 1
                }
            })

        result = self.es.search(index=self.hospital_index, body={
            "size": 10,
            "query": {
                "bool": {
                    "must": must_list
                }
            }
        })
        hospital_affiliation = []
        for hos in result['hits']['hits']:
            hos = hos['_source']
            hospital_affiliation.append(hos)
        return hospital_affiliation

    def get_taxonomy(self, query: Dict[str, str]):
        taxonomy_ids = query.get("taxonomy_ids", "")
        taxonomy_grouping = query.get("taxonomy_grouping", "")
        taxonomy_description = query.get(
            "taxonomy_classification/specialization", "")

        taxonomy_ids = taxonomy_ids if taxonomy_ids is not None else ""
        taxonomy_grouping = taxonomy_grouping if taxonomy_grouping is not None else ""
        taxonomy_description = taxonomy_description if taxonomy_description is not None else ""

        if taxonomy_grouping in GROUPING_MAPS:
            taxonomy_grouping = GROUPING_MAPS[taxonomy_grouping]
        else:
            taxonomy_grouping = ""

        result, _ = self.query_taxonomy(
            taxonomy_ids, taxonomy_grouping, taxonomy_description)
        taxonomy = []
        for t in result['hits']['hits']:
            t = t['_source']
            taxonomy.append(t)
        return taxonomy
