import pytest
from flask import g

from app import app
from app.models import mainDB
from app.models.user import User
from app.models.celtsLabor import CeltsLabor
from app.models.term import Term
from app.models.event import Event
from app.models.eventRsvp import EventRsvp

from app.logic.celtsLabor import updateCeltsLaborFromLsf, collapsePositions, refreshCeltsLaborRecords, getCeltsLaborHistory, getActiveLaborStudents, inviteLaborStudentsToEvent
from app.logic import celtsLabor

@pytest.mark.integration
def test_collapsePositions():
    positionList = [{'positionTitle': 'Fake Position', 
                     'termCode': '202000', 
                     'laborStart': -2021, 
                     'laborEnd': -2022, 
                     'jobType': 'Primary', 
                     'wls': '1', 
                     'termName': 'AY 2020-2021'}, 
                    {'positionTitle': 'Fake Position', 
                     'termCode': '202000', 
                     'laborStart': -2022, 
                     'laborEnd': -2023, 
                     'jobType': 'Primary', 
                     'wls': '1', 
                     'termName': 'AY 2021-2022'}, 
                    {'positionTitle': 'Fake Position But a Leader', 
                     'termCode': '202000', 
                     'laborStart': -2023, 
                     'laborEnd': -2024, 
                     'jobType': 'Primary', 
                     'wls': '1', 
                     'termName': 'AY 2022-2023'},
                    {"positionTitle": "Fake Position In The Summer",
                     "termCode": "202013",
                     "laborStart": 12-13-2021,
                     "laborEnd": 12-13-2022,
                     "jobType": "Primary", 
                     "wls": "1", 
                     "termName": "AY 2021-2022"}]

    collapsed = collapsePositions(positionList)
    assert collapsed == {'Fake Position': ['2020-2021', '2021-2022'], 
                         'Fake Position But a Leader': ['2022-2023'], 
                         'Fake Position In The Summer': ['2021-2022']}

@pytest.mark.integration
def test_refreshCeltsLaborRecords():
    '''
    Assert that the CeltsLabor table contains what we expect. 

    Assert that records passed in throught laborDict are added as expect. 
    
    Assert that the original record for ayisie is deleted and the new record 
    from laborDict is now in the table. 
    '''
    with mainDB.atomic() as transaction:
        CeltsLabor.delete().execute()
        
        ayisie = User.get_by_id('ayisie')
        neillz = User.get_by_id('neillz')

        CeltsLabor.create(user = ayisie, 
                          positionTitle = "Bonner Manager", 
                          term = Term.get_by_id(3), 
                          isAcademicYear = False)

        celtsLaborSelect = CeltsLabor.select()
        celtsLaborRecords = [row.user for row in celtsLaborSelect]

        summer2021 = Term.get_by_id(3)
        assert ayisie in celtsLaborRecords
        assert neillz not in celtsLaborRecords
        
        ayisieOriginalPosition = list(CeltsLabor.select().where(CeltsLabor.user == "ayisie"))
        
        assert ayisieOriginalPosition[0].positionTitle == "Bonner Manager"
        assert ayisieOriginalPosition[0].term == summer2021
        assert ayisieOriginalPosition[0].isAcademicYear == False

        updatedLaborDict = {"neillz": {'Fake Position': ['2020-2021', '2021-2022'], 
                                       'Fake Position But a Leader': ['2022-2023'], 
                                       'Fake Position In The Summer': ['2021-2022']
                                      },
                            "ayisie": {'Not Bonner Manager': ['2020-2021']}
                           }

        refreshCeltsLaborRecords(updatedLaborDict)
        celtsLaborSelect = CeltsLabor.select()
        celtsLaborTest = [row.user for row in celtsLaborSelect]
        assert ayisie  in celtsLaborTest 
        assert neillz in celtsLaborTest

        # Check that the position record for ayisie in base data is no longer in the table but the new one that 
        # that was passed in with laborDict is. 
        Fall2020 = Term.get_by_id(1)
        ayisieNewPosition = list(CeltsLabor.select().where(CeltsLabor.user == "ayisie"))
        assert ayisieNewPosition[0].positionTitle == "Not Bonner Manager"
        assert ayisieNewPosition[0].term == Fall2020
        assert ayisieNewPosition[0].isAcademicYear == True
        assert "Bonner Manager" not in ayisieNewPosition

        transaction.rollback()
        
def demoLsfData(): 
    '''
    Mock up of the JSON resonse data that is returend from the LSF endpoint.
    '''
    fakeLsfData = {"B00751864":[{"positionTitle": "Fake Position", #neilz
                                 "termCode": "202000",
                                 "laborStart": 12-13-2020,
                                 "laborEnd": 12-13-2021,
                                 "jobType": "Primary", 
                                 "wls": "1", 
                                 "termName": "AY 2020-2021"},
                                {"positionTitle": "Fake Position",
                                 "termCode": "202000",
                                 "laborStart": 12-13-2021,
                                 "laborEnd": 12-13-2022,
                                 "jobType": "Primary", 
                                 "wls": "1", 
                                 "termName": "AY 2021-2022"},
                                {"positionTitle": "Fake Position But a Leader",
                                 "termCode": "202000",
                                 "laborStart": 12-13-2022,
                                 "laborEnd": 12-13-2023,
                                 "jobType": "Primary", 
                                 "wls": "1", 
                                 "termName": "AY 2022-2023"},
                                {"positionTitle": "Fake Position In The Summer",
                                 "termCode": "202013",
                                 "laborStart": 12-13-2021,
                                 "laborEnd": 12-13-2022,
                                 "jobType": "Primary", 
                                 "wls": "1", 
                                 "termName": "AY 2021-2022"},
                                {"positionTitle": "Fake Position Not In AY or Summer",
                                 "termCode": "202004",
                                 "laborStart": 12-13-2021,
                                 "laborEnd": 12-13-2022,
                                 "jobType": "Primary", 
                                 "wls": "1", 
                                 "termName": "AY 2021-2022"}],
                   "B00751360":[{"positionTitle": "Fake Position Tyler", # partont
                                 "termCode": "202000",
                                 "laborStart": 12-13-2020,
                                 "laborEnd": 12-13-2021,
                                 "jobType": "Primary", 
                                 "wls": "1", 
                                 "termName": "AY 2020-2021"}],
                   "B00759117":[{"positionTitle": "Fake Position Karina", # agliullovak
                                 "termCode": "202000",
                                 "laborStart": 12-13-2020,
                                 "laborEnd": 12-13-2021,
                                 "jobType": "Primary", 
                                 "wls": "1", 
                                 "termName": "AY 2020-2021"}]
                                }
    return fakeLsfData

# Tell getCeltsLaborFromLsf to use demoLsfData instead of trying to actually hit the LSF endpoint.
celtsLabor.getCeltsLaborFromLsf = demoLsfData

@pytest.mark.integration
def test_updateCeltsLaborFromLsf():
    '''
    Assert that the CeltsLabor table contains what we expect. 
    
    Call the function and assert that the records that were supossed to be added were 
    and that the records that were already in the table are also still there. 
    '''
    with mainDB.atomic() as transaction: 
        CeltsLabor.delete().execute()

        mupotsal = User.get_by_id('mupotsal')
        ayisie = User.get_by_id('ayisie')
        neillz = User.get_by_id('neillz')
        agliullovak = User.get_by_id('agliullovak')
        partont = User.get_by_id('partont')
        
        CeltsLabor.create(user = ayisie, 
                          positionTitle = "Bonner Manager", 
                          term = Term.get_by_id(3), 
                          isAcademicYear = False)
        
        CeltsLabor.create(user = mupotsal, 
                          positionTitle = "Habitat For Humanity Cord.", 
                          term = Term.get_by_id(2), 
                          isAcademicYear = True)
        
        celtsLaborSelect = CeltsLabor.select()
        celtsLaborRecords = [row.user for row in celtsLaborSelect]

        assert ayisie in celtsLaborRecords 
        assert mupotsal in celtsLaborRecords 
        assert neillz not in celtsLaborRecords
        assert agliullovak not in celtsLaborRecords
        assert partont not in celtsLaborRecords

        updateCeltsLaborFromLsf()    
        Fall2020 = Term.get_by_id(1)
        Fall2024 = Term.get_by_id(4)

        celtsLaborSelect = CeltsLabor.select()
        celtsLaborTest = [row.user for row in celtsLaborSelect]
        
        assert agliullovak in celtsLaborTest
        assert partont in celtsLaborTest
        assert neillz in celtsLaborTest
        assert ayisie in celtsLaborTest 
        assert mupotsal in celtsLaborTest

        newZachPositions = list(CeltsLabor.select().where(CeltsLabor.user == "neillz"))
        
        assert newZachPositions[0].positionTitle == "Fake Position"
        assert newZachPositions[0].term == Fall2020
        assert newZachPositions[0].isAcademicYear == True
        assert newZachPositions[1].positionTitle == "Fake Position"
        assert newZachPositions[1].term == Fall2024
        assert newZachPositions[1].isAcademicYear == True
        # Check that "Fake Position Not In AY or Summer" was not added to the table since it was not 
        # held in either of the terms we are wanting to record. 
        for position in newZachPositions:
            assert "Fake Position Not In AY or Summer" not in position.positionTitle

        transaction.rollback()

@pytest.mark.integration
def test_getCeltsLaborHistory():
    with mainDB.atomic() as transaction: 
        CeltsLabor.delete().execute()

        mupotsal = User.get_by_id('mupotsal')
        ayisie = User.get_by_id('ayisie')

        CeltsLabor.create(user = ayisie, 
                          positionTitle = "Bonner Manager", 
                          term = Term.get_by_id(3), 
                          isAcademicYear = False)
        
        CeltsLabor.create(user = mupotsal, 
                          positionTitle = "Habitat For Humanity Cord.", 
                          term = Term.get_by_id(2), 
                          isAcademicYear = False)


        testDataAyisieHistory = [('Bonner Manager', 'Summer 2021')]

        testDataMupotsalHistory = [('Habitat For Humanity Cord.', 'Spring 2021')]

        assert testDataAyisieHistory == getCeltsLaborHistory(ayisie)
        assert testDataMupotsalHistory == getCeltsLaborHistory(mupotsal)

        CeltsLabor.create(user = mupotsal, 
                          positionTitle = "Bonner Manager", 
                          term = Term.get_by_id(1), 
                          isAcademicYear = True)

        #this is to test if there are two different celts labor in a academic year it no longers show AY 2020-2021 instead shows Fall and Spring in ascending order
        testDataMupotsalHistoryFallSpring = [('Bonner Manager', 'AY 2020-2021'), ('Habitat For Humanity Cord.', 'Spring 2021')]

        assert testDataMupotsalHistoryFallSpring == getCeltsLaborHistory(mupotsal)

        transaction.rollback()

@pytest.mark.integration
def test_getActiveLaborStudents():
    with mainDB.atomic() as transaction:
        CeltsLabor.delete().execute()
        fall2020, spring2021, fall2021 = Term.get_by_id(1), Term.get_by_id(2), Term.get_by_id(4)

        CeltsLabor.create(user="neillz", positionTitle="AY Position", term=fall2020, isAcademicYear=True)
        CeltsLabor.create(user="ayisie", positionTitle="Spring Position", term=spring2021, isAcademicYear=False)

        # academic-year positions count for Fall and Spring of that year
        assert [s.username for s in getActiveLaborStudents(fall2020)] == ["neillz"]
        assert sorted(s.username for s in getActiveLaborStudents(spring2021)) == ["ayisie", "neillz"]
        # nobody is active in a different academic year
        assert getActiveLaborStudents(fall2021) == []

        transaction.rollback()

@pytest.mark.integration
def test_inviteLaborStudentsToEvent():
    with mainDB.atomic() as transaction:
        with app.app_context():
            g.current_user = "ramsayb2"
            CeltsLabor.delete().execute()
            spring2021 = Term.get_by_id(2)
            CeltsLabor.create(user="neillz", positionTitle="AY Position", term=Term.get_by_id(1), isAcademicYear=True)
            CeltsLabor.create(user="ayisie", positionTitle="Spring Position", term=spring2021, isAcademicYear=False)

            event = Event.create(name="Labor Meeting", term=spring2021, program=9, description="", location="CELTS",
                                 startDate="2021-02-01", timeStart="12:00", timeEnd="13:00", isLaborOnly=True)
            # no labor student is RSVP'd yet, so the event doesn't count as invited
            assert not event.laborStudentsInvited

            # ayisie already RSVP'd, so only neillz is added
            EventRsvp.create(user="ayisie", event=event)
            assert [s.username for s in inviteLaborStudentsToEvent(event)] == ["neillz"]
            assert EventRsvp.select().where(EventRsvp.event == event).count() == 2
            assert event.laborStudentsInvited

            # running it again adds nobody
            assert inviteLaborStudentsToEvent(event) == []
            assert EventRsvp.select().where(EventRsvp.event == event).count() == 2

            # with no active labor students there is nobody to invite, so the event counts as invited
            emptyTermEvent = Event.create(name="Labor Meeting", term=Term.get_by_id(4), program=9, description="", location="CELTS",
                                          startDate="2021-09-01", timeStart="12:00", timeEnd="13:00", isLaborOnly=True)
            assert inviteLaborStudentsToEvent(emptyTermEvent) == []
            assert emptyTermEvent.laborStudentsInvited

        transaction.rollback()
