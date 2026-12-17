import requests
import json
from datetime import datetime
from peewee import DoesNotExist
from collections import defaultdict
from app import app
from app.models.user import User
from app.models.celtsLabor import CeltsLabor
from app.models.term import Term
from app.models.event import Event
from app.models.eventRsvp import EventRsvp
from app.logic.createLogs import createRsvpLog

def getCeltsLaborFromLsf():
    """
        Make a call to the LSF endpoint which returns all CELTS student labor records. 

        The returned data is a dictionary with B# key and value that is a list of dicts that contain the labor information. 

    """
    try: 
        lsfUrl = f"{app.config['lsf_url'].strip('/')}/api/org/2084"
        response = requests.get(lsfUrl)
        return response.json()
    except json.decoder.JSONDecodeError: 
        print(f'Response from {lsfUrl} was not JSON.\n' + response.text)
        return {}
    except KeyError as e: 
        print(f'Make sure you have "lsf_url" set in your local-override config file.')
        raise(e)

def updateCeltsLaborFromLsf():
    """
        Parse the LSF response object so that it is only labor records for summer and academic years.

        Input: JSON response
                {'B#': [{'positionTitle': 'Position Title',
                         'termCode': 'Term Code', 
                         'laborStart': Labor Start Date, 
                         'laborEnd': Labor End Date, 
                         'jobType': 'Job Type',
                         'wls': 'WLS Lvl',
                         'termName': 'Term Name'}],
                 'B#': [{'positionTitle': 'Position Title',
                         'termCode': 'Term Code', 
                         'laborStart': Labor Start Date, 
                         'laborEnd': Labor End Date, 
                         'jobType': 'Job Type',
                         'wls': 'WLS Lvl',
                         'termName': 'Term Name'}]}
    """
    laborDict = getCeltsLaborFromLsf()
    
    studentLaborDict = {}
    for key, value in laborDict.items(): 
        try: 
            username = User.get(bnumber = key)
            # All term codes for summer end with 13 and all term codes for an academic year end in 00 and those are the only terms we want to record.
            studentLaborDict[username] = collapsePositions([p for p in value if str(p["termCode"])[-2:] in ["00","13"]])
        except DoesNotExist: 
            pass

    refreshCeltsLaborRecords(studentLaborDict)

def collapsePositions(positionList):
    '''
        Parse position information from the JSON response and return only the position title and term title 

        Input: [{'positionTitle': 'Position Title',
                 'termCode': 'Term Code', 
                 'laborStart': Labor Start Date, 
                 'laborEnd': Labor End Date, 
                 'jobType': 'Job Type',
                 'wls': 'WLS Lvl',
                 'termName': 'Term Name'}]
        
        Returned:{'Position Title': ['Term Name']}

    '''
    laborPositionDict = defaultdict(list)

    for position in positionList:
        laborPositionDict[position['positionTitle']].append(position['termName'].replace("AY ", ""))

    return laborPositionDict

def refreshCeltsLaborRecords(laborDict):
    """
        Input: Dictionary containing CELTS labor information
                {'username1': {'positionTitle': ['termName'],
                               'positionTitle': ['termName']},
                'username2': {'positionTitle': ['termName', 'termName']}
                }

        Delete records for the students that are currently in the CeltsLabor table
        if they are also in the laborDict and save content of laborDict to the table. 
    """
    
    celtsLabor = []
    for key, value in laborDict.items():
        for positionTitle, termNames in value.items():
            for term in termNames: 
                termTableMatch = Term.select() 
                isAcademicYear = False

                if term[0].isalpha(): # Fall, Spring, Summer
                    termTableMatch = termTableMatch.where(Term.description == term)
                else: # e.g., 2025-2026
                    termTableMatch = termTableMatch.where(Term.academicYear == term, Term.description % "Fall%")
                    isAcademicYear = True

                try:
                    laborTerm = termTableMatch.get()
                    celtsLabor.append({"user": key,
                                       "positionTitle": positionTitle,
                                       "term": laborTerm,
                                       "isAcademicYear": isAcademicYear})    
                except DoesNotExist:
                    pass
                    
    CeltsLabor.delete().where(CeltsLabor.user << [username['user'] for username in celtsLabor]).execute()                         
    CeltsLabor.insert_many(celtsLabor).on_conflict_replace().execute()
    
def getCeltsLaborHistory(volunteer):
    
    laborHistoryList = list(CeltsLabor.select(CeltsLabor.positionTitle, 
                                              CeltsLabor.id,
                                              CeltsLabor.isAcademicYear,
                                              Term.description, 
                                              Term.academicYear, 
                                              Term.isSummer)
                                      .join(Term, on=(CeltsLabor.term == Term.id))
                                      .where(CeltsLabor.user == volunteer)
                                      .order_by(Term.termOrder.asc()))

    return [(p.positionTitle, f"AY {p.term.academicYear}" if p.isAcademicYear else p.term.description) for p in laborHistoryList]

def getActiveLaborStudents(term):
    """
        Return the students who hold a CELTS labor position during the given term.

        Academic-year positions are stored on the Fall term of that year, so they also
        count for the Spring term of the same academic year. This is the same rule the
        labor attendance report uses (laborAttendanceByTerm in volunteerSpreadsheet.py).
    """
    return list(User.select()
                    .join(CeltsLabor)
                    .join(Term)
                    .where((CeltsLabor.term == term) |
                           ((CeltsLabor.isAcademicYear == True) & (Term.academicYear == term.academicYear)))
                    .distinct()
                    .order_by(User.lastName, User.firstName))

def inviteLaborStudentsToEvent(event):
    """
        RSVP every active labor student for the event's term to the event, and record
        each one in the event's RSVP log. Marks the event as invited, unless there were
        no active labor students to invite.
    """
    activeStudents = getActiveLaborStudents(event.term)
    if not activeStudents:
        return []

    alreadyRsvped = {rsvp.user_id for rsvp in EventRsvp.select(EventRsvp.user).where(EventRsvp.event == event)}
    newStudents = [student for student in activeStudents if student.username not in alreadyRsvped]

    if newStudents:
        rsvpTime = datetime.now()
        EventRsvp.insert_many([{"user": student, "event": event, "rsvpTime": rsvpTime} for student in newStudents]).execute()
        for student in newStudents:
            createRsvpLog(eventId=event.id, content=f"Added {student.fullName} to RSVP list.")

    event.laborStudentsInvited = True
    event.save(only=[Event.laborStudentsInvited])

    return newStudents
