import json
import datetime
from peewee import JOIN, DoesNotExist
from http import cookies
from playhouse.shortcuts import model_to_dict
from flask import request, render_template, jsonify, g, abort, flash, redirect, url_for, make_response, session, request
from dateutil.relativedelta import relativedelta


from app.controllers.main import main_bp
from app import app
from app.models.term import Term
from app.models.user import User
from app.models.note import Note
from app.models.event import Event
from app.models.program import Program
from app.models.interest import Interest
from app.models.eventRsvp import EventRsvp
from app.models.celtsLabor import CeltsLabor
from app.models.programBan import ProgramBan
from app.models.profileNote import ProfileNote
from app.models.insuranceInfo import InsuranceInfo
from app.models.certification import Certification
from app.models.programManager import ProgramManager
from app.models.backgroundCheck import BackgroundCheck
from app.models.emergencyContact import EmergencyContact
from app.models.courseInstructor import CourseInstructor
from app.models.backgroundCheckType import BackgroundCheckType

from app.logic.events import getUpcomingEventsForUser, getParticipatedEventsForUser, getTrainingEvents, getEventRsvpCountsForTerm, getUpcomingVolunteerOpportunitiesCount, getVolunteerOpportunities, getBonnerEvents, getCeltsLabor, getEngagementEvents, getPastVolunteerOpportunitiesCount
from app.logic.transcript import *
from app.logic.loginManager import logout
from app.logic.searchUsers import searchUsers
from app.logic.utils import selectSurroundingTerms
from app.logic.celtsLabor import getCeltsLaborHistory
from app.logic.createLogs import createRsvpLog, createActivityLog
from app.logic.certification import getCertRequirementsWithCompletion
from app.logic.landingPage import getManagerProgramDict, getActiveEventTab
from app.logic.minor import toggleMinorInterest, declareMinorInterest, getCommunityEngagementByTerm, getEngagementTotal
from app.logic.participants import hasGoneToTraining, unattendedRequiredEvents, getParticipationStatusForTrainings, checkUserRsvp, addPersonToEvent
from app.logic.users import *

@main_bp.route('/logout', methods=['GET'])
def redirectToLogout():
    return redirect(logout())

@main_bp.route('/', methods=['GET'])
def landingPage():

    managerProgramDict = getManagerProgramDict(g.current_user)
    # Optimize the query to fetch programs with non-canceled, non-past events in the current term
  
    programsWithEventsList = list(Program.select(Program, Event)
                                         .join(Event)
                                         .where((Event.term == g.current_term) & (Event.isCanceled == False))
                                         .distinct()
                                         .execute())  # Ensure only unique programs are included
    # Limit returned list to events in the future
    futureEvents = [p for p in programsWithEventsList if not p.event.isPastEnd]

    return render_template("/main/landingPage.html",
                           managerProgramDict=managerProgramDict,
                           term=g.current_term,
                           programsWithEventsList = futureEvents)




@main_bp.route('/goToEventsList/<programID>', methods=['GET'])
def goToEventsList(programID):
    return {"activeTab": getActiveEventTab(programID)}

@main_bp.route('/eventsList/<selectedTerm>', methods=['GET'], defaults={'activeTab': "volunteerOpportunities", 'programID': 0})
@main_bp.route('/eventsList/<selectedTerm>/', methods=['GET'], defaults={'activeTab': "volunteerOpportunities", 'programID': 0})
@main_bp.route('/eventsList/<selectedTerm>/<activeTab>', methods=['GET'], defaults={'programID': 0})
@main_bp.route('/eventsList/<selectedTerm>/<activeTab>/<programID>', methods=['GET'])
def events(selectedTerm, activeTab, programID):

    currentTime = datetime.datetime.now()
    listOfTerms = Term.select().order_by(Term.termOrder)
    participantRSVP = EventRsvp.select(EventRsvp, Event).join(Event).where(EventRsvp.user == g.current_user)
    rsvpedEventsID = [event.event.id for event in participantRSVP]

    term = g.current_term
    if selectedTerm:
        term = selectedTerm
        
    # Make sure we have a Term object
    term = Term.get_or_none(Term.id == term)
    if term is None:
        term = Term.get(Term.isCurrentTerm == True)

    currentEventRsvpAmount = getEventRsvpCountsForTerm(term)
    volunteerOpportunities = getVolunteerOpportunities(term)
    countUpcomingVolunteerOpportunities = getUpcomingVolunteerOpportunitiesCount(term, currentTime)
    countPastVolunteerOpportunities = getPastVolunteerOpportunitiesCount(term, currentTime)
    trainingEvents = getTrainingEvents(term, g.current_user)
    engagementEvents = getEngagementEvents(term)
    bonnerEvents = getBonnerEvents(term)
    celtsLabor = getCeltsLabor(term)

    managersProgramDict = getManagerProgramDict(g.current_user)

    # Fetch toggle state from session    
    toggleState = request.args.get('toggleState', 'unchecked')

    # compile all volunteer opportunitiesevents into one list
    studentEvents = []
    for studentEvent in volunteerOpportunities.values():
        studentEvents += studentEvent # add all contents of studentEvent to the studentEvents list

    # Get the count of all term events for each category to display in the event list page.
    volunteerOpportunitiesCount: int = len(studentEvents)
    countUpcomingVolunteerOpportunitiesCount: int = len(countUpcomingVolunteerOpportunities)
    countPastVolunteerOpportunitiesCount: int = len(countPastVolunteerOpportunities)
    trainingEventsCount: int = len(trainingEvents)
    engagementEventsCount: int = len(engagementEvents)
    bonnerEventsCount: int = len(bonnerEvents)
    celtsLaborCount: int = len(celtsLabor)

    # gets only upcoming events to display in indicators
    if (toggleState == 'unchecked'):
        for event in trainingEvents:
            if event.isPastEnd:
                trainingEventsCount -= 1
        for event in engagementEvents:
            if event.isPastEnd:
                engagementEventsCount -= 1
        for event in bonnerEvents:
            if event.isPastEnd:
                bonnerEventsCount -= 1
        for event in celtsLabor:
            if event.isPastEnd:
                celtsLaborCount -= 1
            
    # Handle ajax request for Event category header number notifiers and toggle
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({
            "volunteerOpportunitiesCount": volunteerOpportunitiesCount,
            "countPastVolunteerOpportunitiesCount": countPastVolunteerOpportunitiesCount,
            "countUpcomingVolunteerOpportunitiesCount": countUpcomingVolunteerOpportunitiesCount,
            "trainingEventsCount": trainingEventsCount,
            "engagementEventsCount": engagementEventsCount,
            "bonnerEventsCount": bonnerEventsCount,
            "celtsLaborCount": celtsLaborCount,
            "toggleStatus": toggleState
        })
    return render_template("/events/eventList.html",
                            selectedTerm = term,
                            volunteerOpportunities = volunteerOpportunities,
                            trainingEvents = trainingEvents,
                            engagementEvents = engagementEvents,
                            bonnerEvents = bonnerEvents,
                            celtsLabor = celtsLabor,
                            listOfTerms = listOfTerms,
                            rsvpedEventsID = rsvpedEventsID,
                            currentEventRsvpAmount = currentEventRsvpAmount,
                            currentTime = currentTime,
                            user = g.current_user,
                            activeTab = activeTab,
                            programID = int(programID),
                            managersProgramDict = managersProgramDict,
                            countUpcomingVolunteerOpportunities = countUpcomingVolunteerOpportunities,
                            countPastVolunteerOpportunities = countPastVolunteerOpportunities,
                            toggleState = toggleState,
                            )

@main_bp.route('/profile/<username>', methods=['GET'])
def viewUsersProfile(username):   
    """
    This function displays the information of a volunteer to the user
    """
    try:
        volunteer = User.get(User.username == username)
    except Exception as e:
        if g.current_user.isAdmin:
            flash(f"{username} does not exist! ", category='danger')
            return redirect(url_for('admin.studentSearchPage'))
        else:
            abort(403)  # Error 403 if non admin/student-staff user trys to access via url

    if (g.current_user == volunteer) or g.current_user.isAdmin: 
        upcomingEvents = getUpcomingEventsForUser(volunteer)
        participatedEvents = getParticipatedEventsForUser(volunteer)
        programs = Program.select()
        if not g.current_user.isBonnerScholar and not g.current_user.isAdmin:
            programs = programs.where(Program.isBonnerScholars == False)
        interests = Interest.select(Interest, Program).join(Program).where(Interest.user == volunteer)
        programsInterested = [interest.program for interest in interests]

        rsvpedEventsList = EventRsvp.select(EventRsvp, Event).join(Event).where(EventRsvp.user == volunteer)
        rsvpedEvents = [event.event.id for event in rsvpedEventsList]

        programManagerPrograms = ProgramManager.select(ProgramManager, Program).join(Program).where(ProgramManager.user == volunteer)
        permissionPrograms = [entry.program.id for entry in programManagerPrograms]

        allBackgroundHistory = getUserBGCheckHistory(volunteer)
        backgroundTypes = list(BackgroundCheckType.select())
        

        eligibilityTable = []
        
        for program in programs:
            banNotes = list(ProgramBan.select(ProgramBan, Note)
                                    .join(Note, on=(ProgramBan.banNote == Note.id))
                                    .where(ProgramBan.user == volunteer,
                                           ProgramBan.program == program,
                                           ProgramBan.endDate > datetime.datetime.now()).execute())
            onTranscriptQuery = list(ProgramBan.select(ProgramBan)
                                .where(ProgramBan.user == volunteer, 
                                      ProgramBan.program == program,
                                      ProgramBan.unbanNote.is_null(), 
                                      ProgramBan.removeFromTranscript == 0))
            
            onTranscript = True if len(onTranscriptQuery) > 0 else False
            userParticipatedTrainingEvents = getParticipationStatusForTrainings(program, [volunteer], g.current_term)
            try:
                allTrainingsComplete = False not in [attended for event, attended in userParticipatedTrainingEvents[username]] # Did volunteer attend all events
            except KeyError:
                allTrainingsComplete = False
            noteForDict = banNotes[-1].banNote.noteContent if banNotes else ""
            eligibilityTable.append({"program": program,
                                     "completedTraining": allTrainingsComplete,
                                     "trainingList": userParticipatedTrainingEvents,
                                     "isNotBanned": (not banNotes),
                                     "banNote": noteForDict,
                                     "onTranscript": onTranscript}),

        profileNotes = ProfileNote.select().where(ProfileNote.user == volunteer)

        bonnerRequirements = getCertRequirementsWithCompletion(certification=Certification.BONNER, username=volunteer)

        managersProgramDict = getManagerProgramDict(g.current_user)
        managersList = [id[1] for id in managersProgramDict.items()]
        totalSustainedEngagements = getEngagementTotal(getCommunityEngagementByTerm(volunteer))

        handbookOverdue = getHandbookStatus(volunteer)
        training = hasGoneToTraining(g.current_user, g.current_term)

        return render_template ("/main/userProfile.html",
                                username=username,
                                programs = programs,
                                programsInterested = programsInterested,
                                upcomingEvents = upcomingEvents,
                                participatedEvents = participatedEvents,
                                rsvpedEvents = rsvpedEvents,
                                permissionPrograms = permissionPrograms,
                                eligibilityTable = eligibilityTable,
                                volunteer = volunteer,
                                backgroundTypes = backgroundTypes,
                                allBackgroundHistory = allBackgroundHistory,
                                currentDateTime = datetime.datetime.now(),
                                profileNotes = profileNotes,
                                bonnerRequirements = bonnerRequirements,
                                managersList = managersList,
                                participatedInLabor = getCeltsLaborHistory(volunteer),
                                totalSustainedEngagements = totalSustainedEngagements,
                                handbookOverdue = handbookOverdue,
                                training = training,
                            )
    abort(403)

def getHandbookStatus(volunteer):
    handbookOverdue = False
    if not volunteer.signatureTerm or volunteer.signatureTerm.academicYear != g.current_term.academicYear:
        handbookOverdue = True
    return handbookOverdue

@main_bp.route('/profile/<username>/emergencyContact', methods=['GET', 'POST'])
def emergencyContactInfo(username):
    """
    This loads the Emergency Contact Page
    """
    if not (g.current_user.username == username or g.current_user.isCeltsAdmin):
        abort(403)

    user = User.get(User.username == username)
    
    if request.method == 'GET':
        readOnly = g.current_user.username != username
        contactInfo = EmergencyContact.get_or_none(EmergencyContact.user_id == username)
        return render_template ("/main/emergencyContactInfo.html",
                                username=username,
                                contactInfo=contactInfo,
                                readOnly=readOnly
                                )

    elif request.method == 'POST':
        if g.current_user.username != username:
            abort(403)

        rowsUpdated = EmergencyContact.update(**request.form).where(EmergencyContact.user == username).execute()
        if not rowsUpdated:
            EmergencyContact.create(user = username, **request.form)

        createActivityLog(f"{g.current_user.fullName} updated {user.fullName}'s emergency contact information.")
        flash('Emergency contact information saved successfully!', 'success') 
        
        if request.args.get('action') == 'exit':
            return redirect (f"/profile/{username}")
        else:
            return redirect (f"/profile/{username}/insuranceInfo")

@main_bp.route('/profile/<username>/insuranceInfo', methods=['GET', 'POST'])
def insuranceInfo(username):
    """
    This loads the Insurance Information Page
    """
    if not (g.current_user.username == username or g.current_user.isCeltsAdmin):
            abort(403)
    
    user = User.get(User.username == username)

    if request.method == 'GET':
        readOnly = g.current_user.username != username
        userInsuranceInfo = InsuranceInfo.get_or_none(InsuranceInfo.user == username)
        return render_template ("/main/insuranceInfo.html",
                                username=username,
                                userInsuranceInfo=userInsuranceInfo,
                                readOnly=readOnly
                                )

    # Save the form data
    elif request.method == 'POST':
        if g.current_user.username != username:
            abort(403)

        InsuranceInfo.replace({**request.form, "user": username}).execute()

        createActivityLog(f"{g.current_user.fullName} updated {user.fullName}'s insurance information.")
        flash('Insurance information saved successfully!', 'success') 

        if request.args.get('action') == 'exit':
            return redirect (f"/profile/{username}")
        else:
            return redirect (f"/profile/{username}/emergencyContact")

@main_bp.route('/profile/<username>/travelForm', methods=['GET', 'POST'])
def travelForm(username):
    if not (g.current_user.username == username or g.current_user.isCeltsAdmin):
        abort(403)

    user = (User.select(User, EmergencyContact, InsuranceInfo)
                .join(EmergencyContact, JOIN.LEFT_OUTER).switch()
                .join(InsuranceInfo, JOIN.LEFT_OUTER)
                .where(User.username == username).limit(1))
    if not list(user):
        abort(404)
    userList = list(user.dicts())[0]
    userList = [{key: value if value else '' for (key, value) in userList.items()}]

    return render_template ('/main/travelForm.html',
                            userList = userList
                            )

@main_bp.route('/event/<eventID>/travelForm', methods=['GET', 'POST'])
def eventTravelForm(eventID):
    try:
        event = Event.get_by_id(eventID)
    except DoesNotExist as e:
        print(f"No event found for {eventID}", e)
        abort(404)

    if not (g.current_user.isCeltsAdmin):
        abort(403)

    if request.method == "POST" and request.form.getlist("username") !=  []:
        usernameList = request.form.getlist("username")
        usernameList = usernameList.copy()
        userList = []
        for username in usernameList:
            user = (User.select(User, EmergencyContact, InsuranceInfo)
                        .join(EmergencyContact, JOIN.LEFT_OUTER).switch()
                        .join(InsuranceInfo, JOIN.LEFT_OUTER)
                        .where(User.username == username).limit(1))
            if not list(username):
                abort(404)
            userData = list(user.dicts())[0]
            userData = {key: value if value else '' for (key, value) in userData.items()}
            userList.append(userData)
            
        
    else:
        return redirect(f"/event/{eventID}/volunteer_details")
            
     
    return render_template ('/main/travelForm.html',
                           usernameList = usernameList,
                           userList = userList,
                           )

@main_bp.route("/profile/addNote", methods=["POST"])
def addNote():
    try:
        noteData = getProfileNoteData(
            request.form,
            includeUsername=True,
        )
        addProfileNote(**noteData)
        flash("Successfully added profile note", "success")
    except Exception as error:
        print("Error adding profile note:", error)
        flash("Failed to add profile note", "danger")
        return str(error), 500
    return "success"
@main_bp.route("/<username>/editNote", methods=["POST"])
def editProfileNote(username):
    try:
        noteData = getProfileNoteData( request.form,  includeId=True, )
        profileNote = ProfileNote.get_by_id(noteData["profileNoteID"]  )
        if (profileNote.user.username != username or (profileNote.note.createdBy != g.current_user and not g.current_user.isCeltsAdmin) ):
            abort(403)
        updateProfileNote(**noteData)
        flash("Successfully updated profile note", "success")
    except Exception as error:
        print("Error updating profile note:", error)
        flash("Failed to update profile note", "danger")
        return str(error), 500
    return "success"  
@main_bp.route('/<username>/deleteNote', methods=['POST'])
def deleteNote(username):
    """
    This function deletes a note from the user's profile.
    """
    try:
        deleteProfileNote(request.form["id"])
        flash("Successfully deleted profile note", "success")
    except Exception as e:
        print("Error deleting note", e)
        flash("Failed to delete profile note", "danger")
    return "success"

# ===========================Ban===============================================
@main_bp.route('/<username>/ban/<program_id>', methods=['POST'])
def ban(program_id, username):
    """
    This function updates the ban status of a username either when they are banned from a program.
    program_id: the primary id of the program the student is being banned from
    username: unique value of a user to correctly identify them
    """
    postData = request.form
    banNote = postData["note"] # This contains the note left about the change
    banEndDate = postData["endDate"] # Contains the date the ban will no longer be effective
    
    try:
        banUser(program_id, username, banNote, banEndDate, g.current_user)
        programInfo = Program.get(int(program_id))
        flash("Successfully marked the volunteer as ineligible", "success")
        createActivityLog(f'Marked {username} as ineligible from {programInfo.programName} until {banEndDate}.')
        return "Successfully marked the volunteer as ineligible."
    except Exception as e:
        print("Error while updating ban", e)
        flash("Failed to mark the volunteer as ineligible", "danger")
        return "Failed to mark the volunteer as ineligible", 500

# ===========================Unban===============================================
@main_bp.route('/<username>/unban/<program_id>', methods=['POST'])
def unban(program_id, username):
    """
    This function updates the ban status of a username either when they are unbanned from a program.
    program_id: the primary id of the program the student is being unbanned from
    username: unique value of a user to correctly identify them
    """
    postData = request.form
    unbanNote = postData["note"] # This contains the note left about the change
    try:
        unbanUser(program_id, username, unbanNote, g.current_user)
        programInfo = Program.get(int(program_id))
        createActivityLog(f'marked {username} as eligible from {programInfo.programName}.')
        flash("Successfully marked the volunteer as eligible", "success")
        return "Successfully marked the volunteer as eligible"

    except Exception as e:
        print("Error while updating Unban", e)
        flash("Failed to mark the volunteer as eligible", "danger")
        return "Failed to mark the volunteer as eligible", 500

@main_bp.route('/<username>/addInterest/<program_id>', methods=['POST'])
def addInterest(program_id, username):
    """
    This function adds a program to the list of programs a user interested in
    program_id: the primary id of the program the student is adding interest of
    username: unique value of a user to correctly identify them
    showFlash (optional form field): send "false" to suppress the flash message
    """
    showFlash = request.form.get("showFlash", "true").lower() != "false"
    try:
        success = addUserInterest(program_id, username)
        if success:
            if showFlash:
                flash("Successfully added " + Program.get_by_id(program_id).programName + " as an interest", "success")
            return jsonify(model_to_dict(User.get_or_none(User.username == username)))
        else:
            if showFlash:
                flash("Was unable to add " + Program.get_by_id(program_id).programName + " as an interest.", "danger")
            return "Unable to add interest", 500

    except Exception as e:
        print(e)
        return "Error Updating Interest", 500

@main_bp.route('/<username>/removeInterest/<program_id>', methods=['POST'])
def removeInterest(program_id, username):
    """
    This function removes a program to the list of programs a user interested in
    program_id: the primary id of the program the student is adding interest of
    username: unique value of a user to correctly identify them
    showFlash (optional form field): send "false" to suppress the flash message
    isFromRoster (optional form field): if set, the success flash names the student (used by the roster page)
    """
    showFlash = request.form.get("showFlash", "true").lower() != "false"
    isFromRoster = request.form.get("isFromRoster")
    try:
        removed = removeUserInterest(program_id, username)
        programName = Program.get_by_id(program_id).programName
        if removed:
            if showFlash:
                if isFromRoster:
                    flash("Successfully removed interest for " + User.get_by_id(username).fullName + " from " + programName, "success")
                else:
                    flash("Successfully removed " + programName + " as an interest.", "success")
            return ""
        else:
            if showFlash:
                flash("Was unable to remove " + programName + " as an interest.", "danger")
            return "Unable to remove interest", 500
    except Exception as e:
        print(e)
        return "Error Updating Interest", 500

@main_bp.route('/rsvpForEvent', methods = ['POST'])
def volunteerRegister():
    """
    This function selects the user ID and event ID and registers the user
    for the event they have clicked register for.
    """
    event = Event.get_by_id(request.form['id'])
    program = event.program
    user = g.current_user
    now = datetime.datetime.now()
    isEligible = False if isBannedFromEvent(user, event) else True

    personAdded = False
    if isEligible:
        personAdded = addPersonToEvent(user, event)
        if personAdded:
            flash("Successfully registered for event!","success")
        else:
            flash(f"RSVP Failed due to an unknown error.", "danger")
    else:
        flash(f"Cannot RSVP. Contact CELTS administrators: {app.config['celts_admin_contact']}.", "danger")

    if 'from' in request.form:
        if request.form['from'] == 'ajax':
            return ''
    return redirect(url_for("admin.eventDisplay", eventId=event.id))

@main_bp.route('/rsvpRemove', methods = ['POST'])
def RemoveRSVP():
    """
    This function deletes the user ID and event ID from database when RemoveRSVP is clicked
    """
    eventData = request.form
    event = Event.get_by_id(eventData['id'])

    currentRsvpParticipant = EventRsvp.get(EventRsvp.user == g.current_user, EventRsvp.event == event)
    logBody = "withdrew from the waitlist" if currentRsvpParticipant.rsvpWaitlist else "un-RSVP'd"
    currentRsvpParticipant.delete_instance()
    createRsvpLog(event.id, f"{g.current_user.fullName} {logBody}.")
    flash("Successfully unregistered for event!", "success")
    if 'from' in eventData:
        if eventData['from'] == 'ajax':
            return ''
    return redirect(url_for("admin.eventDisplay", eventId=event.id))

@main_bp.route('/profile/<username>/serviceTranscript', methods = ['GET'])
def serviceTranscript(username):
    user = User.get_or_none(User.username == username)
    if user is None:
        abort(404)
    if user != g.current_user and not g.current_user.isAdmin:
        abort(403)

    slCourses = getSlCourseTranscript(username)
    totalHours = getTotalHours(username)
    allEventTranscript = getProgramTranscript(username)
    zeroHourEvents = getZeroHourEvents(username)
    startDate = getStartYear(username)
    return render_template('main/serviceTranscript.html',
                            allEventTranscript = allEventTranscript,
                            zeroHourEvents = zeroHourEvents,
                            slCourses = slCourses.objects(),
                            totalHours = totalHours,
                            startDate = startDate,
                            userData = user)

@main_bp.route('/profile/<username>/updateTranscript/<program_id>', methods=['POST'])
def updateTranscript(username, program_id):
    # Check user permissions
    user = User.get_or_none(User.username == username)
    if user is None:
        abort(404)
    if user != g.current_user and not g.current_user.isAdmin:
        abort(403)

    # Get the data sent from the client-side JavaScript
    data = request.json

    # Retrieve removeFromTranscript value from the request data
    removeFromTranscript = data.get('removeFromTranscript')

    # Update the ProgramBan object matching the program_id and username
    try:
        bannedProgramForUser = ProgramBan.get((ProgramBan.program == program_id) & (ProgramBan.user == user) & (ProgramBan.unbanNote.is_null()))
        bannedProgramForUser.removeFromTranscript = removeFromTranscript
        bannedProgramForUser.save()
        return jsonify({'status': 'success'})
    except ProgramBan.DoesNotExist:
        return jsonify({'status': 'error', 'message': 'ProgramBan not found'})


@main_bp.route('/searchUser/<query>', methods = ['GET'])
def searchUser(query):

    category= request.args.get("category")

    '''Accepts user input and queries the database returning results that matches user search'''
    try:
        query = query.strip()
        search = query.upper()
        splitSearch = search.split()
        searchResults = searchUsers(query,category)
        return searchResults
    except Exception as e:
        print(e)
        return "Error in searching for user", 500

@main_bp.route('/contributors',methods = ['GET'])
def contributors():
    return render_template("/contributors.html")

@main_bp.route('/updateDietInformation', methods = ['GET', 'POST'])
def getDietInfo():
    dietaryInfo = request.form
    user = dietaryInfo["user"]
    dietInfo = dietaryInfo["dietInfo"]

    if (g.current_user.username == user) or g.current_user.isAdmin:
        updateDietInfo(user, dietInfo)
        userInfo = User.get(User.username == user)
        if len(dietInfo) > 0:
            createActivityLog(f"Updated {userInfo.fullName}'s dietary restrictions to {dietInfo}.") if dietInfo.strip() else None 
        else:
            createActivityLog(f"Deleted all {userInfo.fullName}'s dietary restrictions dietary restrictions.")


    return " "

@main_bp.route('/profile/<username>/indicateInterest', methods=['POST'])
def indicateMinorInterest(username):
    if g.current_user.isCeltsAdmin or g.current_user.username == username:
        data = request.get_json()
        isAdding = data.get("isAdding", False)

        toggleMinorInterest(username, isAdding)

    else:
        abort(403)
    
    return ""

@main_bp.route('/profile/<username>/updateMinorDeclaration', methods=["POST"])
def updateMinorDeclaration(username):
    if g.current_user.isCeltsAdmin or g.current_user.username == username:
        declareMinorInterest(username)
        flash("Candidate minor successfully updated", "success")
    else:
        flash("Error updating candidate minor status", "danger")
        abort(403)
        
    tab = request.args.get("tab", "interested")
    return redirect(url_for('admin.manageMinor', tab=tab))

@main_bp.route('/extravaganza', methods=['GET'])
def extravaganza():
    programs = Program.select().where(Program.isOtherCeltsSponsored == False, 
                                      Program.programName != "Hunger Initiatives", 
                                      Program.programName != "Bonner Scholars")
    interests = Interest.select(Interest, Program).join(Program).where(Interest.user == g.current_user)
    programsInterested = [interest.program for interest in interests]

    upcomingAllVolunteers = (Event.select()
                                 .join(Term)
                                 .where(Event.isAllVolunteerTraining, 
                                        Term.academicYear == g.current_term.academicYear,
                                        Event.deletionDate == None, 
                                        Event.isCanceled == False)
                             )
    for training in upcomingAllVolunteers:
        training.startDate = training.startDate.strftime("%b %d")
        training.timeStart = training.timeStart.strftime("%I:%M %p")

    upcomingTrainings = (Event.select()
                             .join(Term)
                             .where(Event.isTraining, 
                                    Term.academicYear == g.current_term.academicYear,
                                    Event.deletionDate == None, 
                                    Event.isCanceled == False)
                        )

    for training in upcomingTrainings:
        training.startDate = training.startDate.strftime("%b %d")
        training.timeStart = training.timeStart.strftime("%I:%M %p")

    return render_template("main/extravanganzaWelcome.html",
                           programs = programs,
                           programsInterested = programsInterested,
                           upcomingTrainings = upcomingTrainings,
                           upcomingAllVolunteers = upcomingAllVolunteers
                           )
