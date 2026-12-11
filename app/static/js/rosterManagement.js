import searchUser from './searchUser.js'

$(document).ready(function(){
    var dt = $('#rosterTable').DataTable();

    searchUser("searchStudentsInput", callback, true, null, "currentStudents");   // initialize ONCE

  $("#searchIcon").click(function (e) {
    e.preventDefault();
    callback($("#searchStudentsInput").val());
  });

  $("#searchStudentsInput").focus();

  $("#dismissModal").click(function() {
    location.reload();
  })
});

function callback(selected) {
  var form = $("#searchStudentForm");
  form.attr("action", "/" + selected["username"] + "/addInterest/" + form.data("program"));    
  $("#searchStudentForm").submit();  
}

$('#searchStudentForm').on('submit', function(e) {
    e.preventDefault(); // stops the browser's normal form submission/redirect

  var formData = $(this).serialize(); // or new FormData(this) if you have file inputs
  $.ajax({
    url: $(this).attr('action'),
    type: $(this).attr('method') || 'POST',
    data: { showFlash: false },
    success: function(response) {
        var targetDiv = $("#addedNameDivTarget");
        var targetP = $("#addedNameToClone").clone();
        targetDiv.append(targetP);
        var targetSpan = targetP.find(".addedNameTarget");
        targetSpan.text(response['firstName'] + " " + response["lastName"]);
        targetP.attr("hidden", false);
    },
    error: function(xhr, status, error) {
        var targetDiv = $("#addedNameDivTarget");
        var targetP = $("#addedNameToClone");
        var targetSpan = targetP.find(".addedNameTarget");
        targetP.html(targetSpan);
        targetSpan.text("Uh oh... something went wrong. Contact a CELTS staff member.");
        targetP.attr("hidden", false);
        console.log(status, error);
    }
  })
});

$("#exportRoster").click(function() {
  var year = $(this).data("year");
  var program = $(this).data('program');
  $.ajax({
    url: "/exportRosters/" + program + "/" + year,
    type: 'GET',
    xhrFields: { responseType: "blob" },
  success: function(blob, status, xhr) {
      msgFlash("Download Successful", "success");
      var filename = 'download.xlsx'; // fallback if header is missing/unparseable
      var disposition = xhr.getResponseHeader('Content-Disposition');
      if (disposition) {
        // handles both: filename="report.xlsx" and filename=report.xlsx
        var match = disposition.match(/filename\*?=(?:UTF-\d['"]*)?["']?([^"';\n]+)["']?/i);
        if (match && match[1]) {
          filename = decodeURIComponent(match[1]);
        }
      }

    var xlsxBlob = new Blob([blob], {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    });

    var url = window.URL.createObjectURL(xlsxBlob);
    var a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },
  error: function(xhr, status, error) {
    console.log(status, error);
  }
  })
})

$(".removeInterestModal").click(function() {
  const removeInterestWarning = document.getElementById('removeInterestWarning');
  removeInterestWarning.dataset.username = $(this).data('student');
  removeInterestWarning.dataset.programID = $(this).data('programId');
  removeInterestWarning.dataset.studentName = $(this).data('studentName');
  $('#removeInterestStudentName').text(removeInterestWarning.dataset.studentName);
  $('#removeInterestWarning').modal("toggle");
});

$("#removeInterestedStudent").click(function() {
  const removeInterestWarning = document.getElementById('removeInterestWarning');
  const username = removeInterestWarning.dataset.username;
  const programID = removeInterestWarning.dataset.programID;
  $.ajax({
    method: "POST",
    url: "/" + username + "/" + "removeInterest" + "/" + programID,
    data:  {isFromRoster: 1},
    success: function(response) {
        reloadWithAccordion("rosterMain")  //  Reloading page after user clicks on the remove interest button
    },
    error: function(request, status, error) {
      console.log(status,error);
      reloadWithAccordion("rosterMain")
    }
  });
});

$('#removeInterestWarning').on('hidden.bs.modal', function() {
  $('#removeInterestStudentName').text('');
  delete this.dataset.username;
  delete this.dataset.programID;
  delete this.dataset.studentName;
});